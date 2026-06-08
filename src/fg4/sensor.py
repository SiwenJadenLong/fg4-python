"""FG4Sensor — Python facade around the fg4_capture C worker.

The C worker (see c_worker/fg4_capture.c) owns the RP1 PIO state
machines and streams period counts on stdout, one line per measurement:

    <axis_id> <period_counts>\n   where axis_id is 0/1/2 for X/Y/Z

This module:
  - Spawns the C worker as a subprocess
  - Reads its stdout on a daemon thread, keeping the latest count per
    axis under a lock
  - On read(): returns a Reading dataclass with calibrated nT per axis
  - On read_raw(): returns the raw period counts (for debugging)

Mock-mode (``mock=True``, default for tests): no subprocess, no binary
required. Tests call :meth:`_inject_mock_period` to push synthetic
counts directly into the internal cache. This lets the calibration
math and the read/raw paths be exercised on any host (macOS, CI)
without /dev/pio0 or libpio.so.

Real-mode (``mock=False``): pass ``subprocess_path`` to the
``fg4_capture`` binary (built from ``c_worker/``). It will spawn,
configure /dev/pio0, and start streaming.
"""

from __future__ import annotations

import logging
import shlex
import subprocess
import threading
import time
from dataclasses import dataclass

from fg4.calibration import hz_to_nT, period_counts_to_hz
from fg4.exceptions import FG4ChannelError, FG4Error, FG4NotReady
from fg4.registers import (
    AXIS_LABELS,
    DEFAULT_PIN_X,
    DEFAULT_PIN_Y,
    DEFAULT_PIN_Z,
    DEFAULT_REF_CLK_HZ,
    PIO_COUNTER_START,
    SM_X,
    SM_Y,
    SM_Z,
)

logger = logging.getLogger(__name__)

# Sentinel for "saturated counter never advanced" — fg4_capture would
# print 0 in this pathological case (period_counts = 0xFFFFFFFF - 0xFFFFFFFF).
_BAD_COUNT = 0


@dataclass(frozen=True)
class RawReading:
    """Latest raw PIO output, one entry per axis."""

    period_x: int | None
    period_y: int | None
    period_z: int | None
    ref_clk_hz: int
    timestamp: float


@dataclass(frozen=True)
class Reading:
    """Calibrated reading: nT per axis (and an optional NTC temp slot)."""

    x_nT: float
    y_nT: float
    z_nT: float
    temp_c: float | None
    timestamp: float


class FG4Sensor:
    """High-level driver for the FG-4 fluxgate magnetometer."""

    def __init__(
        self,
        *,
        pin_x: int = DEFAULT_PIN_X,
        pin_y: int = DEFAULT_PIN_Y,
        pin_z: int = DEFAULT_PIN_Z,
        ref_clk_hz: int = DEFAULT_REF_CLK_HZ,
        mock: bool = True,
        subprocess_path: str = "fg4_capture",
        subprocess_extra_args: tuple[str, ...] = (),
    ) -> None:
        self._pins: tuple[int, int, int] = (pin_x, pin_y, pin_z)
        self._ref_clk_hz = int(ref_clk_hz)
        self._mock = bool(mock)
        self._subprocess_path = subprocess_path
        self._subprocess_extra_args = tuple(subprocess_extra_args)

        # Latest per-axis count (None = no measurement yet). 3-entry list
        # indexed by SM_X / SM_Y / SM_Z (which are 0/1/2).
        self._latest_counts: list[int | None] = [None, None, None]
        self._latest_ts: float = 0.0
        self._lock = threading.Lock()

        # Per-axis zero-field offsets in Hz. Used by hz_to_nT().
        self._offsets_hz: list[float] = [0.0, 0.0, 0.0]

        # Subprocess + reader thread (None until start()).
        self._proc: subprocess.Popen | None = None
        self._reader_thread: threading.Thread | None = None
        self._stop_event = threading.Event()

        # Back-compat hook for tests written against the prior ctypes
        # design (which expected a `_pio_handle` attribute to be None
        # in mock mode).
        self._pio_handle = None

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def start(self) -> None:
        """Spawn fg4_capture and start consuming its stdout. No-op in mock mode."""
        if self._mock:
            return
        if self._proc is not None:
            return

        argv = [self._subprocess_path]
        argv.extend(
            ["--pins", f"X={self._pins[0]},Y={self._pins[1]},Z={self._pins[2]}"]
        )
        argv.extend(self._subprocess_extra_args)

        logger.info("FG4Sensor: spawning %s", shlex.join(argv))
        try:
            self._proc = subprocess.Popen(
                argv,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                bufsize=1,  # line-buffered
            )
        except FileNotFoundError as exc:
            raise FG4Error(
                f"FG4Sensor: cannot find fg4_capture at {self._subprocess_path!r}. "
                "Build it from c_worker/ and either install to /usr/local/bin "
                "or pass subprocess_path=... pointing at the built binary."
            ) from exc

        self._stop_event.clear()
        self._reader_thread = threading.Thread(
            target=self._reader_loop, name="fg4-reader", daemon=True
        )
        self._reader_thread.start()

    def stop(self) -> None:
        """Terminate the subprocess (if any) and stop the reader thread."""
        self._stop_event.set()
        if self._proc is not None:
            try:
                self._proc.terminate()
                self._proc.wait(timeout=2.0)
            except subprocess.TimeoutExpired:
                self._proc.kill()
                try:
                    self._proc.wait(timeout=1.0)
                except subprocess.TimeoutExpired:
                    pass
            self._proc = None
        if self._reader_thread is not None:
            self._reader_thread.join(timeout=2.0)
            self._reader_thread = None

    def __enter__(self) -> FG4Sensor:
        self.start()
        return self

    def __exit__(self, *exc) -> None:
        self.stop()

    # ------------------------------------------------------------------
    # Reader thread
    # ------------------------------------------------------------------

    def _reader_loop(self) -> None:
        """Consume stdout of fg4_capture, update _latest_counts.

        Each input line is `<axis_id> <period_counts>`. Bad lines are
        skipped silently (the C worker should never emit them, but
        defensive parsing means a stray line can't crash the thread).
        """
        assert self._proc is not None
        assert self._proc.stdout is not None
        for line in self._proc.stdout:
            if self._stop_event.is_set():
                break
            parts = line.split()
            if len(parts) != 2:
                continue
            try:
                axis = int(parts[0])
                counts = int(parts[1])
            except ValueError:
                continue
            if axis < 0 or axis >= 3:
                continue
            with self._lock:
                self._latest_counts[axis] = counts
                self._latest_ts = time.time()

    # ------------------------------------------------------------------
    # Reading
    # ------------------------------------------------------------------

    def read(self) -> Reading:
        """Return the latest calibrated reading.

        Raises:
          FG4NotReady       if any axis has never produced a measurement
          FG4ChannelError   if any axis's last count is 0 or saturated
        """
        with self._lock:
            counts = tuple(self._latest_counts)
            ts = self._latest_ts

        if any(c is None for c in counts):
            missing = [AXIS_LABELS[i] for i, c in enumerate(counts) if c is None]
            raise FG4NotReady(
                f"FG4Sensor.read(): axes {missing} have not produced a measurement yet"
            )

        cx, cy, cz = (int(c) for c in counts if c is not None)  # type: ignore[arg-type]

        for axis_idx, c in enumerate((cx, cy, cz)):
            if c <= _BAD_COUNT or c == PIO_COUNTER_START:
                raise FG4ChannelError(
                    channel=AXIS_LABELS[axis_idx],
                    message=(
                        f"axis {AXIS_LABELS[axis_idx]}: bad period count {c} "
                        "(saturated counter / no edges)"
                    ),
                )

        hz_x = period_counts_to_hz(cx, self._ref_clk_hz)
        hz_y = period_counts_to_hz(cy, self._ref_clk_hz)
        hz_z = period_counts_to_hz(cz, self._ref_clk_hz)

        return Reading(
            x_nT=hz_to_nT(hz_x, offset_hz=self._offsets_hz[0]),
            y_nT=hz_to_nT(hz_y, offset_hz=self._offsets_hz[1]),
            z_nT=hz_to_nT(hz_z, offset_hz=self._offsets_hz[2]),
            temp_c=None,  # NTC not yet wired through; reserved for future
            timestamp=ts if ts > 0 else time.time(),
        )

    def read_raw(self) -> RawReading:
        """Return the latest raw period counts per axis (no calibration)."""
        with self._lock:
            counts = tuple(self._latest_counts)
            ts = self._latest_ts
        return RawReading(
            period_x=counts[0],
            period_y=counts[1],
            period_z=counts[2],
            ref_clk_hz=self._ref_clk_hz,
            timestamp=ts if ts > 0 else time.time(),
        )

    # ------------------------------------------------------------------
    # Offsets
    # ------------------------------------------------------------------

    def set_offsets(self, x_hz: float, y_hz: float, z_hz: float) -> None:
        """Set per-axis zero-field offsets (subtracted from Hz before scaling)."""
        self._offsets_hz = [float(x_hz), float(y_hz), float(z_hz)]

    @property
    def offset_hz_x(self) -> float:
        return self._offsets_hz[0]

    @property
    def offset_hz_y(self) -> float:
        return self._offsets_hz[1]

    @property
    def offset_hz_z(self) -> float:
        return self._offsets_hz[2]

    # ------------------------------------------------------------------
    # Mock injection (tests only)
    # ------------------------------------------------------------------

    def _inject_mock_period(self, sm: int, period_counts: int) -> None:
        """Push a synthetic period count for an axis (mock mode only).

        Tests use this to exercise the read/conversion path without
        spawning a subprocess or touching real hardware.
        """
        if not self._mock:
            raise RuntimeError(
                "_inject_mock_period requires mock=True; in real mode counts come "
                "from the fg4_capture subprocess"
            )
        if sm not in (SM_X, SM_Y, SM_Z):
            raise FG4Error(f"sm must be SM_X/SM_Y/SM_Z, got {sm!r}")
        with self._lock:
            self._latest_counts[sm] = int(period_counts)
            self._latest_ts = time.time()
