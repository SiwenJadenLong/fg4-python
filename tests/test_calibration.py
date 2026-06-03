"""Unit tests for fg4.calibration - pure math, no I/O."""

from __future__ import annotations

import math

import pytest

from fg4.calibration import (
    MAX_FIELD_NT,
    MAX_FREQ_HZ,
    MIN_FREQ_HZ,
    SENSITIVITY_NT_PER_HZ,
    hz_to_nT,
    period_counts_to_hz,
    period_counts_to_nT,
    validate_field_nT,
)
from fg4.exceptions import FG4Error

# ----------------------------------------------------------------------
# period_counts_to_hz
# ----------------------------------------------------------------------


@pytest.mark.parametrize(
    "period_counts, ref_clk_hz, expected_hz",
    [
        # 125 MHz / 2500 counts = 50 kHz (low end of FG-4 range)
        (2_500, 125_000_000, 50_000.0),
        # 125 MHz / 1250 counts = 100 kHz
        (1_250, 125_000_000, 100_000.0),
        # 125 MHz / ~1042 counts ~= 120 kHz (high end)
        (1_042, 125_000_000, 125_000_000 / 1_042),
        # 1 MHz / 10 counts = 100 kHz (clean sanity check)
        (10, 1_000_000, 100_000.0),
    ],
)
def test_period_counts_to_hz_known_values(period_counts, ref_clk_hz, expected_hz):
    assert math.isclose(period_counts_to_hz(period_counts, ref_clk_hz), expected_hz, rel_tol=1e-9)


def test_period_counts_to_hz_zero_raises():
    with pytest.raises(FG4Error):
        period_counts_to_hz(0, 125_000_000)


def test_period_counts_to_hz_negative_raises():
    with pytest.raises(FG4Error):
        period_counts_to_hz(-5, 125_000_000)


def test_period_counts_to_hz_zero_ref_clk_raises():
    with pytest.raises(FG4Error):
        period_counts_to_hz(1000, 0)


# ----------------------------------------------------------------------
# hz_to_nT
# ----------------------------------------------------------------------


@pytest.mark.parametrize(
    "hz, sens, offset, expected_nT",
    [
        # 1 Hz over offset at 2 nT/Hz -> 2 nT
        (1.0, 2.0, 0.0, 2.0),
        # 0 Hz at 2 nT/Hz -> 0 nT
        (0.0, 2.0, 0.0, 0.0),
        # Negative deviation
        (-3.0, 2.0, 0.0, -6.0),
        # Offset subtraction
        (100.0, 2.0, 25.0, 150.0),
        # Custom sensitivity
        (10.0, 0.5, 0.0, 5.0),
    ],
)
def test_hz_to_nT_known_values(hz, sens, offset, expected_nT):
    assert hz_to_nT(hz, sens, offset) == pytest.approx(expected_nT)


def test_hz_to_nT_defaults_to_2_nT_per_hz():
    assert hz_to_nT(50.0) == pytest.approx(100.0)
    assert SENSITIVITY_NT_PER_HZ == 2.0


# ----------------------------------------------------------------------
# period_counts_to_nT (composition)
# ----------------------------------------------------------------------


def test_period_counts_to_nT_composition():
    # 125 MHz / 1250 counts = 100 kHz; default 2 nT/Hz -> 200_000 nT
    result = period_counts_to_nT(1_250, 125_000_000)
    assert result == pytest.approx(200_000.0)


def test_period_counts_to_nT_with_offset():
    # If we set the offset to exactly the output frequency, field should be 0.
    hz = 100_000.0
    period_counts = 1_250
    ref_clk_hz = 125_000_000
    assert period_counts_to_nT(period_counts, ref_clk_hz, offset_hz=hz) == pytest.approx(0.0)


def test_period_counts_to_nT_zero_counts_raises():
    with pytest.raises(FG4Error):
        period_counts_to_nT(0, 125_000_000)


# ----------------------------------------------------------------------
# validate_field_nT
# ----------------------------------------------------------------------


@pytest.mark.parametrize("value", [0.0, 1.0, -1.0, MAX_FIELD_NT, -MAX_FIELD_NT])
def test_validate_field_nT_in_range_ok(value):
    validate_field_nT(value)  # must not raise


@pytest.mark.parametrize("value", [MAX_FIELD_NT + 1, -MAX_FIELD_NT - 1, 1e9, -1e9])
def test_validate_field_nT_out_of_range_raises(value):
    with pytest.raises(FG4Error):
        validate_field_nT(value)


def test_constants_sanity():
    assert MIN_FREQ_HZ == 50_000
    assert MAX_FREQ_HZ == 120_000
    assert MAX_FIELD_NT == 70_000
