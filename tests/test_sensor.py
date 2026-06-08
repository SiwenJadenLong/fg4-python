"""Unit tests for fg4.sensor.

These run on any host (macOS, CI, Pi) without /dev/pio0 or libpio.so —
mock mode bypasses the subprocess entirely and lets us inject synthetic
period counts directly. Real-mode (subprocess) coverage is a separate
on-Pi smoke test (see c_worker/README.md + the runbook).
"""

from __future__ import annotations

import pytest

from fg4 import SM_X, SM_Y, SM_Z, FG4Sensor
from fg4.exceptions import FG4ChannelError, FG4NotReady

# ----------------------------------------------------------------------
# Construction.
# ----------------------------------------------------------------------


def test_mock_mode_construction_skips_pio(make_sensor):
    sensor = make_sensor()
    assert sensor is not None
    # Mock mode must not have spawned a subprocess.
    assert sensor._proc is None
    assert sensor._reader_thread is None
    # Back-compat sentinel — used to verify mock-mode path.
    assert sensor._pio_handle is None


def test_default_pin_assignments(make_sensor):
    sensor = make_sensor()
    assert sensor._pins == (17, 27, 22)


def test_custom_pin_assignments():
    sensor = FG4Sensor(pin_x=5, pin_y=6, pin_z=7, mock=True)
    assert sensor._pins == (5, 6, 7)


def test_inject_requires_mock_mode():
    sensor = FG4Sensor(mock=True)
    sensor._mock = False  # force the guard branch
    with pytest.raises(RuntimeError):
        sensor._inject_mock_period(SM_X, 1000)


# ----------------------------------------------------------------------
# read() conversion math via mock FIFO injection.
# ----------------------------------------------------------------------


@pytest.mark.parametrize(
    "freq_hz",
    [50_000, 65_000, 80_000, 100_000, 120_000],
)
def test_read_converts_known_frequencies(make_sensor, freq_hz):
    ref_clk_hz = 125_000_000
    period = ref_clk_hz // freq_hz
    sensor = make_sensor(ref_clk_hz=ref_clk_hz)
    for sm in (SM_X, SM_Y, SM_Z):
        sensor._inject_mock_period(sm, period)

    r = sensor.read()
    expected_nT = 2.0 * (ref_clk_hz / period)
    assert r.x_nT == pytest.approx(expected_nT)
    assert r.y_nT == pytest.approx(expected_nT)
    assert r.z_nT == pytest.approx(expected_nT)
    assert r.temp_c is None
    assert r.timestamp > 0


def test_read_per_axis_independent(make_sensor):
    """Each SM's FIFO is read independently and feeds its own axis."""
    sensor = make_sensor(ref_clk_hz=125_000_000)
    sensor._inject_mock_period(SM_X, 1_250)   # 100 kHz
    sensor._inject_mock_period(SM_Y, 2_500)   # 50 kHz
    sensor._inject_mock_period(SM_Z, 1_000)   # 125 kHz

    r = sensor.read()
    assert r.x_nT == pytest.approx(200_000.0)
    assert r.y_nT == pytest.approx(100_000.0)
    assert r.z_nT == pytest.approx(250_000.0)


def test_read_raises_not_ready_when_no_axis_seen_yet(make_sensor):
    sensor = make_sensor()
    with pytest.raises(FG4NotReady):
        sensor.read()


def test_read_raises_not_ready_when_partial(make_sensor):
    """Only some axes have data — should still NotReady, listing the missing ones."""
    sensor = make_sensor()
    sensor._inject_mock_period(SM_X, 1_250)
    # Y and Z still None
    with pytest.raises(FG4NotReady) as excinfo:
        sensor.read()
    assert "y" in str(excinfo.value)
    assert "z" in str(excinfo.value)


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
    for sm in (SM_X, SM_Y, SM_Z):
        sensor._inject_mock_period(sm, 1_250)  # 100 kHz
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
# Subprocess (real-mode) — error path only; full path is on-Pi smoke test.
# ----------------------------------------------------------------------


def test_real_mode_start_raises_when_binary_missing():
    """start() must raise FG4Error (not FileNotFoundError) when binary missing."""
    from fg4.exceptions import FG4Error
    sensor = FG4Sensor(mock=False, subprocess_path="/nonexistent/fg4_capture_DNE")
    with pytest.raises(FG4Error):
        sensor.start()
