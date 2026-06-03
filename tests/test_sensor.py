"""Unit tests for fg4.sensor using the FakeI2C fixture."""

from __future__ import annotations

import pytest

from fg4 import FG4Sensor
from fg4.exceptions import FG4ChannelError, FG4NotReady, FG4ProtocolMismatch
from fg4.registers import (
    STATUS_DATA_READY,
    STATUS_X_ERR,
    STATUS_Y_ERR,
    STATUS_Z_ERR,
)

# ----------------------------------------------------------------------
# WHO_AM_I / init
# ----------------------------------------------------------------------


def test_init_accepts_correct_who_am_i(make_i2c):
    i2c = make_i2c()
    sensor = FG4Sensor(i2c)
    assert sensor is not None


def test_init_rejects_wrong_who_am_i(make_i2c):
    i2c = make_i2c(who_am_i=0x00)
    with pytest.raises(FG4ProtocolMismatch):
        FG4Sensor(i2c)


# ----------------------------------------------------------------------
# read()
# ----------------------------------------------------------------------


def test_read_returns_correct_nT_values(make_i2c):
    # ref_clk_hz=125_000_000 -> 125 MHz; period=1250 -> 100 kHz; *2 nT/Hz = 200000 nT
    # That's above the +/-70 uT range but we're testing the math here,
    # not the validator (the validator is a separate explicit call).
    # Use a more realistic case: period=2500 -> 50 kHz -> 100_000 nT (still over range,
    # but realistic for a strong field). Pick something tractable: period=2000 -> 62.5 kHz
    # -> 125_000 nT. Just check math precisely.
    i2c = make_i2c(
        ref_clk_hz=125_000_000,
        period_x=1_250,
        period_y=2_500,
        period_z=1_000,
    )
    sensor = FG4Sensor(i2c)
    r = sensor.read()
    # X: 125e6 / 1250 = 100_000 Hz * 2 = 200_000 nT
    assert r.x_nT == pytest.approx(200_000.0)
    # Y: 125e6 / 2500 = 50_000 Hz * 2 = 100_000 nT
    assert r.y_nT == pytest.approx(100_000.0)
    # Z: 125e6 / 1000 = 125_000 Hz * 2 = 250_000 nT
    assert r.z_nT == pytest.approx(250_000.0)
    assert r.temp_c is None  # NTC conversion is TODO
    assert r.timestamp > 0


def test_read_raises_not_ready_when_data_ready_bit_clear(make_i2c):
    i2c = make_i2c(status=0x00)  # data_ready = 0
    sensor = FG4Sensor(i2c)
    with pytest.raises(FG4NotReady):
        sensor.read()


@pytest.mark.parametrize(
    "err_bit, channel",
    [
        (STATUS_X_ERR, "x"),
        (STATUS_Y_ERR, "y"),
        (STATUS_Z_ERR, "z"),
    ],
)
def test_read_raises_channel_error(make_i2c, err_bit, channel):
    i2c = make_i2c(status=STATUS_DATA_READY | err_bit)
    sensor = FG4Sensor(i2c)
    with pytest.raises(FG4ChannelError) as excinfo:
        sensor.read()
    assert excinfo.value.channel == channel


# ----------------------------------------------------------------------
# Offsets
# ----------------------------------------------------------------------


def test_offsets_applied_per_axis(make_i2c):
    # Period 1250 at 125 MHz ref = 100 kHz on every axis.
    i2c = make_i2c(
        ref_clk_hz=125_000_000,
        period_x=1_250,
        period_y=1_250,
        period_z=1_250,
    )
    sensor = FG4Sensor(i2c)
    # If we offset by exactly the output Hz, expected reading is 0 nT.
    sensor.set_offsets(100_000.0, 100_000.0, 100_000.0)
    r = sensor.read()
    assert r.x_nT == pytest.approx(0.0)
    assert r.y_nT == pytest.approx(0.0)
    assert r.z_nT == pytest.approx(0.0)


def test_offsets_default_to_zero(make_i2c):
    i2c = make_i2c()
    sensor = FG4Sensor(i2c)
    assert sensor.offset_hz_x == 0.0
    assert sensor.offset_hz_y == 0.0
    assert sensor.offset_hz_z == 0.0


# ----------------------------------------------------------------------
# read_raw
# ----------------------------------------------------------------------


def test_read_raw_returns_register_values(make_i2c):
    i2c = make_i2c(
        ref_clk_hz=125_000_000,
        period_x=1_000,
        period_y=2_000,
        period_z=3_000,
        temp_raw=1234,
    )
    sensor = FG4Sensor(i2c)
    raw = sensor.read_raw()
    assert raw.ref_clk_hz == 125_000_000
    assert raw.period_x == 1_000
    assert raw.period_y == 2_000
    assert raw.period_z == 3_000
    assert raw.temp_raw == 1234
    assert raw.status & STATUS_DATA_READY
