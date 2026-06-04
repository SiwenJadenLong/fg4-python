"""Pure calibration math for the FG-4 fluxgate magnetometer.

No I/O happens in this module - every function takes plain numbers and returns
plain numbers, which keeps the math trivially testable.

References
----------
FG-4 User Manual V1.1, pp. 2-4: each axis outputs a square wave whose
frequency is linear in magnetic field, with a nominal sensitivity of
2.0 nT per Hz over the +/-70 uT range.
"""

from __future__ import annotations

from fg4.exceptions import FG4Error

# ---------------------------------------------------------------------------
# Constants (FG-4 User Manual V1.1, pp. 2-4).
# ---------------------------------------------------------------------------

#: Nominal FG-4 sensitivity in nanotesla per hertz of output frequency.
SENSITIVITY_NT_PER_HZ: float = 2.0

#: Lower bound of the FG-4 output frequency range, in hertz.
MIN_FREQ_HZ: int = 50_000

#: Upper bound of the FG-4 output frequency range, in hertz.
MAX_FREQ_HZ: int = 120_000

#: Absolute maximum field magnitude per axis, in nanotesla (+/-70 uT).
MAX_FIELD_NT: int = 70_000


def period_counts_to_hz(period_counts: int, ref_clk_hz: int) -> float:
    """Convert PIO reference-clock counts in one FG-4 period into hertz.

    The counts come from the RP1 PIO ``pio_capture`` program, which
    counts ref-clock ticks between consecutive rising edges of the
    FG-4 square-wave output.

    Parameters
    ----------
    period_counts:
        Number of reference-clock ticks the PIO counted between two
        consecutive rising edges of the FG-4 output. Must be > 0.
    ref_clk_hz:
        Reference clock frequency the PIO used, in hertz. Must be > 0.

    Returns
    -------
    float
        Output frequency of the FG-4 axis, in hertz.

    Raises
    ------
    FG4Error
        If either argument is zero or negative (a zero `period_counts` means
        the PIO hasn't seen any edges yet, which is a not-ready condition,
        not a real measurement).
    """
    if period_counts <= 0:
        raise FG4Error(
            f"period_counts must be > 0, got {period_counts!r} "
            "(zero usually means the PIO has not seen any edges yet)"
        )
    if ref_clk_hz <= 0:
        raise FG4Error(f"ref_clk_hz must be > 0, got {ref_clk_hz!r}")
    return ref_clk_hz / period_counts


def hz_to_nT(
    hz: float,
    sensitivity_nT_per_hz: float = SENSITIVITY_NT_PER_HZ,
    offset_hz: float = 0.0,
) -> float:
    """Convert FG-4 output frequency to magnetic field in nanotesla.

    Implements ``field_nT = sensitivity * (hz - offset_hz)`` per the FG-4
    User Manual V1.1, p.2. The offset is a per-axis zero-field calibration
    value that the user (or a future autocal routine) can set.

    Parameters
    ----------
    hz:
        FG-4 output frequency for one axis, in hertz.
    sensitivity_nT_per_hz:
        nT/Hz scale factor. Defaults to the FG-4 nominal value of 2.0 nT/Hz.
    offset_hz:
        Per-axis zero-field offset in hertz. Default 0.

    Returns
    -------
    float
        Magnetic field in nanotesla along that axis.
    """
    return sensitivity_nT_per_hz * (hz - offset_hz)


def period_counts_to_nT(
    period_counts: int,
    ref_clk_hz: int,
    sensitivity_nT_per_hz: float = SENSITIVITY_NT_PER_HZ,
    offset_hz: float = 0.0,
) -> float:
    """Convenience composition: counts -> Hz -> nT in one call.

    See :func:`period_counts_to_hz` and :func:`hz_to_nT` for the underlying
    math and error behavior.
    """
    hz = period_counts_to_hz(period_counts, ref_clk_hz)
    return hz_to_nT(hz, sensitivity_nT_per_hz=sensitivity_nT_per_hz, offset_hz=offset_hz)


def validate_field_nT(value: float) -> None:
    """Raise if `value` is outside the FG-4's +/-70 uT specified range.

    Used as a sanity check after conversion: a reading outside this window
    almost certainly means the input counts were garbage (e.g. firmware glitch,
    sensor saturation, wrong reference clock) and should not be trusted.

    Parameters
    ----------
    value:
        Magnetic field reading in nanotesla.

    Raises
    ------
    FG4Error
        If ``abs(value) > MAX_FIELD_NT``.
    """
    if abs(value) > MAX_FIELD_NT:
        raise FG4Error(
            f"field {value!r} nT is outside FG-4 range +/-{MAX_FIELD_NT} nT"
        )
