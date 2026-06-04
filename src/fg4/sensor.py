"""Public FG4Sensor class - reads FG-4 X/Y/Z via Pi 5 RP1 PIO state machines."""

from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fg4.calibration import (
    SENSITIVITY_NT_PER_HZ,
    hz_to_nT,
    period_counts_to_hz,
)
from fg4.exceptions import FG4ChannelError, FG4NotReady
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

# Path to the .pio source we ship in the package. Loaded by pio_loader at
# init time on the Pi; never read in mock mode.
_PIO_SOURCE_PATH = Path(__file__).with_name("pio_capture.pio")


@dataclass(frozen=True)
class Reading:
    """A converted three-axis reading."""

    x_nT: float
    y_nT: float
    z_nT: float
    temp_c: float | None
    timestamp: float


@dataclass(frozen=True)
class RawReading:
    """Raw period counts per axis, for diagnostics (no conversion)."""

    period_x: int
    period_y: int
    period_z: int
    ref_clk_hz: int
    timestamp: float


class FG4Sensor:
    """Driver for the FG-4 fluxgate magnetometer via Pi 5 RP1 PIO.

    Three RP1 PIO state machines (one per axis) run the ``pio_capture``
    program, which reciprocal-period-counts each FG-4 square-wave output
    against the PIO reference clock. The host converts counts -> Hz -> nT
    via the math in :mod:`fg4.calibration`.

    Parameters
    ----------
    pin_x, pin_y, pin_z:
        BCM GPIO pin numbers for the X / Y / Z axis inputs. Defaults are
        the locked assignments (17 / 27 / 22).
    ref_clk_hz:
        PIO reference clock in Hz. Defaults to 125 MHz.
    sensitivity_nT_per_hz:
        FG-4 nT/Hz scale factor. Defaults to the manual's 2.0 nT/Hz.
    mock:
        If ``True``, skip RP1 / PIOlib initialization entirely; period
        counts must be fed in with :meth:`_inject_mock_period`. This is
        the path used by the unit test suite on non-Pi hosts.
    """

    def __init__(
        self,
        pin_x: int = DEFAULT_PIN_X,
        pin_y: int = DEFAULT_PIN_Y,
        pin_z: int = DEFAULT_PIN_Z,
        ref_clk_hz: int = DEFAULT_REF_CLK_HZ,
        *,
        sensitivity_nT_per_hz: float = SENSITIVITY_NT_PER_HZ,
        mock: bool = False,
    ) -> None:
        self._pins = (pin_x, pin_y, pin_z)
        self._sm_indices = (SM_X, SM_Y, SM_Z)
        self._ref_clk_hz = int(ref_clk_hz)
        self._sensitivity = sensitivity_nT_per_hz
        self._mock = mock
        self._pio_handle: Any | None = None

        self.offset_hz_x: float = 0.0
        self.offset_hz_y: float = 0.0
        self.offset_hz_z: float = 0.0

        # Per-axis mock FIFO (most-recent-wins; matches the PIO `push noblock`
        # semantics). Only used when mock=True.
        self._mock_fifo: dict[int, int] = {SM_X: 0, SM_Y: 0, SM_Z: 0}

        if not mock:
            self._init_pio()

    # ------------------------------------------------------------------
    # Public API.
    # ------------------------------------------------------------------

    def set_offsets(self, x: float, y: float, z: float) -> None:
        """Set per-axis zero-field offsets in hertz (runtime calibration)."""
        self.offset_hz_x = float(x)
        self.offset_hz_y = float(y)
        self.offset_hz_z = float(z)

    def read(self) -> Reading:
        """Read all three axes, converted to engineering units.

        Raises
        ------
        FG4NotReady
            If any axis has no period count available yet.
        FG4ChannelError
            If any axis's period count is invalid (e.g. saturated).
        """
        raw = self.read_raw()

        for label, period in zip(
            AXIS_LABELS, (raw.period_x, raw.period_y, raw.period_z), strict=True
        ):
            if period == 0:
                raise FG4NotReady(f"axis {label!r} has no period count yet")
            if period < 0 or period >= PIO_COUNTER_START:
                # Counter never advanced or saturated -- treat as channel error.
                raise FG4ChannelError(label, f"invalid period count {period} on {label!r}")

        hz_x = period_counts_to_hz(raw.period_x, raw.ref_clk_hz)
        hz_y = period_counts_to_hz(raw.period_y, raw.ref_clk_hz)
        hz_z = period_counts_to_hz(raw.period_z, raw.ref_clk_hz)

        return Reading(
            x_nT=hz_to_nT(hz_x, self._sensitivity, self.offset_hz_x),
            y_nT=hz_to_nT(hz_y, self._sensitivity, self.offset_hz_y),
            z_nT=hz_to_nT(hz_z, self._sensitivity, self.offset_hz_z),
            temp_c=None,  # FG-4 has no temp output; reserved for future NTC.
            timestamp=raw.timestamp,
        )

    def read_raw(self) -> RawReading:
        """Read raw period counts (no conversion) for diagnostics."""
        return RawReading(
            period_x=self._read_period(SM_X),
            period_y=self._read_period(SM_Y),
            period_z=self._read_period(SM_Z),
            ref_clk_hz=self._ref_clk_hz,
            timestamp=time.time(),
        )

    # ------------------------------------------------------------------
    # Test hook (mock mode only).
    # ------------------------------------------------------------------

    def _inject_mock_period(self, sm_index: int, period_counts: int) -> None:
        """Feed a synthetic period count into the mock FIFO for one axis.

        ``sm_index`` is one of :data:`SM_X`, :data:`SM_Y`, :data:`SM_Z`.
        Only valid when the sensor was constructed with ``mock=True``.
        """
        if not self._mock:
            raise RuntimeError("_inject_mock_period requires mock=True")
        if sm_index not in self._mock_fifo:
            raise ValueError(f"unknown SM index {sm_index!r}")
        self._mock_fifo[sm_index] = int(period_counts)

    # ------------------------------------------------------------------
    # Internals.
    # ------------------------------------------------------------------

    def _init_pio(self) -> None:
        """Load pio_capture.pio onto RP1 and claim 3 SMs.

        Import of :mod:`fg4.pio_loader` is deferred to this method so the
        package imports cleanly on hosts without libpiolib installed (mac
        dev boxes, CI runners, the mock test path).
        """
        from fg4 import pio_loader  # local import is intentional

        self._pio_handle = pio_loader.load_pio_program(
            str(_PIO_SOURCE_PATH),
            pin_x=self._pins[0],
            pin_y=self._pins[1],
            pin_z=self._pins[2],
            ref_clk_hz=self._ref_clk_hz,
        )

    def _read_period(self, sm_index: int) -> int:
        """Pop one period count (ref-clock ticks per FG-4 period) from a SM."""
        if self._mock:
            return self._mock_fifo[sm_index]

        from fg4 import pio_loader  # local import; see _init_pio

        assert self._pio_handle is not None, "_init_pio was not called"
        word = pio_loader.read_fifo_word(self._pio_handle, sm_index)
        # The PIO program loads X = 0xFFFFFFFF and decrements on every tick,
        # so period_counts = 0xFFFFFFFF - word.
        return PIO_COUNTER_START - word

    def close(self) -> None:
        """Release PIO resources. Safe to call multiple times."""
        if self._mock or self._pio_handle is None:
            return
        from fg4 import pio_loader

        pio_loader.close(self._pio_handle)
        self._pio_handle = None
