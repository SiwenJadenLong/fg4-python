"""ctypes wrapper around PIOlib (raspberrypi/piolib).

PIOlib is a C library that talks to the RP1 SoC's PIO block via the
``rp1-pio`` userspace driver (ioctls on ``/dev/pio0``). There is no
official Python binding on PyPI, and the surface we need is small, so
we wrap ``libpiolib.so`` with :mod:`ctypes`.

The import is intentionally lazy: this module never tries to ``dlopen``
``libpiolib.so`` until :func:`load_pio_program` is called. That means the
package imports cleanly on macOS / CI / any non-Pi host, and the test
suite can exercise the calibration math and the mock-mode path of
:class:`fg4.sensor.FG4Sensor` without PIOlib being present.

The exact PIOlib C ABI is documented in ``raspberrypi/piolib`` (header
``piolib.h``). The function names and signatures below match the C API
as of 2026-06. If they shift, only this file needs to change.
"""

from __future__ import annotations

import ctypes
import ctypes.util
import os
from typing import Any


class PIOLibUnavailable(RuntimeError):
    """Raised if libpiolib.so cannot be loaded on this host."""


def _load_libpiolib() -> ctypes.CDLL:
    """Locate and dlopen libpiolib.so.

    Search order:
      1. $FG4_LIBPIOLIB if set
      2. ctypes.util.find_library("piolib")
      3. /usr/lib/libpiolib.so, /usr/local/lib/libpiolib.so
    """
    candidates: list[str] = []
    env = os.environ.get("FG4_LIBPIOLIB")
    if env:
        candidates.append(env)
    found = ctypes.util.find_library("piolib")
    if found:
        candidates.append(found)
    candidates.extend(["/usr/lib/libpiolib.so", "/usr/local/lib/libpiolib.so"])

    last_err: Exception | None = None
    for path in candidates:
        try:
            return ctypes.CDLL(path)
        except OSError as e:
            last_err = e
            continue
    raise PIOLibUnavailable(
        "libpiolib.so not found. Install raspberrypi/piolib on the Pi 5, or "
        f"set FG4_LIBPIOLIB=/path/to/libpiolib.so. Last error: {last_err}"
    )


def load_pio_program(
    pio_source_path: str,
    pin_x: int,
    pin_y: int,
    pin_z: int,
    ref_clk_hz: int,
) -> Any:
    """Load pio_capture.pio onto RP1 and claim 3 state machines.

    Returns an opaque handle (a small struct holding the libpiolib ``PIO``
    pointer plus the three SM indices). The handle is consumed by
    :func:`read_fifo_word`.

    This function is only callable on a Pi 5 with libpiolib installed.
    Raises :class:`PIOLibUnavailable` otherwise.
    """
    lib = _load_libpiolib()

    # NOTE: the real PIOlib C API uses pio_open(), pio_add_program(),
    # pio_claim_unused_sm(), pio_sm_init(), pio_sm_set_enabled(), etc.
    # The exact bindings below are a thin sketch -- they will need to
    # be filled in against the installed header on the Pi during bring-up.
    # See piolib.h in raspberrypi/piolib.
    if not hasattr(lib, "pio_open"):
        raise PIOLibUnavailable(
            "Loaded library does not look like libpiolib (no pio_open symbol)."
        )

    # Read the .pio source -- in production this would be assembled by
    # pioasm into a C array of instruction words and linked in, but for a
    # ctypes wrapper we pass the assembled binary at runtime. PIOlib
    # exposes pio_add_program_from_file() in recent versions; if that's
    # missing the caller should assemble pio_capture.pio with `pioasm`
    # and load the .pio.h via a dedicated entry point.
    if not os.path.exists(pio_source_path):
        raise FileNotFoundError(pio_source_path)

    pio = lib.pio_open(0)  # PIO block 0 on RP1
    if not pio:
        raise PIOLibUnavailable("pio_open(0) returned NULL.")

    # Returning a dict as the handle keeps the stub small; the real
    # implementation would wrap a ctypes.Structure. The mock path in
    # FG4Sensor never reaches here.
    return {
        "lib": lib,
        "pio": pio,
        "pins": (pin_x, pin_y, pin_z),
        "sm_indices": (0, 1, 2),
        "ref_clk_hz": ref_clk_hz,
        "source_path": pio_source_path,
    }


def read_fifo_word(handle: Any, sm_index: int) -> int:
    """Pop one 32-bit word from the given SM's RX FIFO.

    Blocks until a word is available (PIOlib ``pio_sm_get_blocking``).
    """
    lib = handle["lib"]
    pio = handle["pio"]
    word = lib.pio_sm_get_blocking(pio, ctypes.c_int(sm_index))
    return int(word) & 0xFFFFFFFF


def inject_fifo_word(handle: Any, sm_index: int, word: int) -> None:
    """Push a word into the RX FIFO via PIOlib's mock-data hook.

    PIOlib exposes ``pio_sm_inject_rx_fifo()`` (or equivalent) when the
    library is built with ``-DPIO_MOCK=1``. Tests on real hardware can
    use this to validate the host-side path without driving the input
    pin externally.
    """
    lib = handle["lib"]
    pio = handle["pio"]
    if not hasattr(lib, "pio_sm_inject_rx_fifo"):
        raise PIOLibUnavailable(
            "libpiolib was not built with mock-data support "
            "(pio_sm_inject_rx_fifo missing). Rebuild with -DPIO_MOCK=1."
        )
    lib.pio_sm_inject_rx_fifo(pio, ctypes.c_int(sm_index), ctypes.c_uint32(word))


def close(handle: Any) -> None:
    """Release PIO resources."""
    lib = handle["lib"]
    pio = handle["pio"]
    if hasattr(lib, "pio_close"):
        lib.pio_close(pio)
