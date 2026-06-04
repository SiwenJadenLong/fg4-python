"""Unit tests for fg4.sensor in mock mode (PIOlib FIFO injection path).

These tests exercise the host-side conversion path (FIFO word -> period
counts -> Hz -> nT) without touching real RP1 PIO hardware. On a Pi 5
with libpiolib built with ``-DPIO_MOCK=1``, the same logic is reachable
through ``pio_loader.inject_fifo_word`` but we don't require that here.
"""

from __future__ import annotations

import pytest

from fg4 import FG4Sensor, SM_X, SM_Y, SM_Z
from fg4.exceptions import FG4ChannelError, FG4NotReady


# ----------------------------------------------------------------------
# Construction.
# ----------------------------------------------------------------------


def test_mock_mode_construction_skips_pio(make_sensor):
    sensor = make_sensor()
    assert sensor is not None
    # Mock mode must not have allocated a PIO handle.
    assert sensor._pio_handle is None


def test_default_pin_assignments(make_sensor):
    sensor = make_sensor()
    assert sensor._pins == (17, 27, 22)


def test_custom_pin_assignments():
    sensor = FG4Sensor(pin_x=5, pin_y=6, pin_z=7, mock=True)
    assert sensor._pins == (5, 6, 7)


def test_inject_requires_mock_mode():
    # We can't construct a non-mock sensor here (no libpiolib on this host),
    # but we can still assert the guard exists on the method itself.
    sensor = FG4Sensor(mock=True)
    sensor._mock = False  # force the guard branch
    with pytest.raises(RuntimeError):
        sensor._inject_mock_period(SM_X, 1000)


# ----------------------------------------------------------------------
# read() conversion math via mock FIFO injection.
# ----------------------------------------------------------------------


@pytest.mark.parametrize(
    # freq_hz spans the FG-4 50-120 kHz range. At ref_clk_hz=125 MHz the
    # corresponding period counts are 125e6 / freq.
    "freq_hz",
    [50_000, 65_000, 80_000, 100_000, 120_000],
)
def test_read_converts_known_frequencies(make_sensor, freq_hz):
    ref_clk_hz = 125_000_000
    period = ref_clk_hz // freq_hz  # integer truncation matches the PIO word
    sensor = make_sensor(ref_clk_hz=ref_clk_hz)
    for sm in (SM_X, SM_Y, SM_Z):
        sensor._inject_mock_period(sm, period)

    r = sensor.read()
    expected_nT = 2.0 * (ref_clk_hz / period)  # 2 nT/Hz sensitivity
    assert r.x_nT == pytest.approx(expected_nT)
    assert r.y_nT == pytest.approx(expected_nT)
    assert r.z_nT == pytest.approx(expected_nT)
    assert r.temp_c is None
    assert r.timestamp > 0


def test_read_per_axis_independent(make_sensor):
    """Each SM's FIFO is read independently and feeds its own axis."""
    sensor = make_sensor(ref_clk_hz=125_000_000)
    # 100 kHz, 50 kHz, 125 kHz respectively.
    sensor._inject_mock_period(SM_X, 1_250)
    sensor._inject_mock_period(SM_Y, 2_500)
    sensor._inject_mock_period(SM_Z, 1_000)

    r = sensor.read()
    assert r.x_nT == pytest.approx(200_000.0)  # 100 kHz * 2 nT/Hz
    assert r.y_nT == pytest.approx(100_000.0)  # 50 kHz * 2 nT/Hz
    assert r.z_nT == pytest.approx(250_000.0)  # 125 kHz * 2 nT/Hz


def test_read_raises_not_ready_when_fifo_empty(make_sensor):
    # Default mock fifo is zero on every axis -- means "no edge captured yet".
    sensor = make_sensor()
    with pytest.raises(FG4NotReady):
        sensor.read()


def test_read_raises_channel_error_on_saturated_counter(make_sensor):
    sensor = make_sensor()
    sensor._inject_mock_period(SM_X, 1_250)
    sensor._inject_mock_period(SM_Y, 1_250)
    # 0xFFFFFFFF means the PIO counter never advanced -> bad axis.
    sensor._inject_mock_period(SM_Z, 0xFFFFFFFF)
    with pytest.raises(FG4ChannelError) as excinfo:
        sensor.read()
    assert excinfo.value.channel == "z"


# ----------------------------------------------------------------------
# Offsets.
# ----------------------------------------------------------------------


def test_offsets_default_to_zero(make_sensor):
    sensor = make_sensor()
    assert sensor.offset_hz_x == 0.0
    assert sensor.offset_hz_y == 0.0
    assert sensor.offset_hz_z == 0.0


def test_offsets_applied_per_axis(make_sensor):
    sensor = make_sensor(ref_clk_hz=125_000_000)
    # All axes at 100 kHz -> 200 000 nT without offset.
    for sm in (SM_X, SM_Y, SM_Z):
        sensor._inject_mock_period(sm, 1_250)
    sensor.set_offsets(100_000.0, 100_000.0, 100_000.0)
    r = sensor.read()
    assert r.x_nT == pytest.approx(0.0)
    assert r.y_nT == pytest.approx(0.0)
    assert r.z_nT == pytest.approx(0.0)


# ----------------------------------------------------------------------
# read_raw.
# ----------------------------------------------------------------------


def test_read_raw_returns_period_counts(make_sensor):
    sensor = make_sensor(ref_clk_hz=125_000_000)
    sensor._inject_mock_period(SM_X, 1_000)
    sensor._inject_mock_period(SM_Y, 2_000)
    sensor._inject_mock_period(SM_Z, 3_000)
    raw = sensor.read_raw()
    assert raw.period_x == 1_000
    assert raw.period_y == 2_000
    assert raw.period_z == 3_000
    assert raw.ref_clk_hz == 125_000_000
    assert raw.timestamp > 0


# ----------------------------------------------------------------------
# pio_loader: import-time safety (must not dlopen on macOS).
# ----------------------------------------------------------------------


def test_pio_loader_import_does_not_dlopen():
    """Importing fg4.pio_loader must not load libpiolib (so macOS/CI works)."""
    import fg4.pio_loader  # must not raise

    assert hasattr(fg4.pio_loader, "load_pio_program")
