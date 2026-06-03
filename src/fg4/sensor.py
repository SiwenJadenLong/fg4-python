"""Public FG4Sensor class - the I2C master driver."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

from fg4.calibration import (
    SENSITIVITY_NT_PER_HZ,
    hz_to_nT,
    period_counts_to_hz,
)
from fg4.exceptions import (
    FG4ChannelError,
    FG4NotReady,
    FG4ProtocolMismatch,
)
from fg4.registers import (
    DEFAULT_I2C_ADDRESS,
    LEN_PERIOD,
    LEN_REF_CLK_HZ,
    LEN_STATUS,
    LEN_TEMP_RAW,
    LEN_WHO_AM_I,
    REG_PERIOD_X,
    REG_PERIOD_Y,
    REG_PERIOD_Z,
    REG_REF_CLK_HZ,
    REG_STATUS,
    REG_TEMP_RAW,
    REG_WHO_AM_I,
    STATUS_DATA_READY,
    STATUS_X_ERR,
    STATUS_Y_ERR,
    STATUS_Z_ERR,
    WHO_AM_I_EXPECTED,
)


@dataclass(frozen=True)
class Reading:
    """A converted reading from all three axes plus temperature."""

    x_nT: float
    y_nT: float
    z_nT: float
    temp_c: float | None
    timestamp: float


@dataclass(frozen=True)
class RawReading:
    """Raw RP2040 register values for diagnostics (no conversion)."""

    status: int
    ref_clk_hz: int
    period_x: int
    period_y: int
    period_z: int
    temp_raw: int
    timestamp: float


class FG4Sensor:
    """Driver for the FG-4 fluxgate magnetometer via an RP2040 counter board.

    The constructor takes a ``busio.I2C``-shaped object (anything with the
    ``writeto_then_readfrom(address, out_buffer, in_buffer)`` method works -
    this includes the real Adafruit Blinka object and the ``FakeI2C`` test
    fixture).

    Parameters
    ----------
    i2c:
        I2C bus object (duck-typed to ``busio.I2C``).
    address:
        7-bit I2C address of the RP2040 counter board. Defaults to ``0x42``.
        TODO: confirm once the firmware ships.
    sensitivity_nT_per_hz:
        nT/Hz scale factor. Defaults to the FG-4 nominal 2.0.
    """

    def __init__(
        self,
        i2c: Any,
        address: int = DEFAULT_I2C_ADDRESS,
        *,
        sensitivity_nT_per_hz: float = SENSITIVITY_NT_PER_HZ,
    ) -> None:
        self._i2c = i2c
        self._address = address
        self._sensitivity = sensitivity_nT_per_hz
        self.offset_hz_x: float = 0.0
        self.offset_hz_y: float = 0.0
        self.offset_hz_z: float = 0.0

        # Verify WHO_AM_I on construction.
        who = self._read_register(REG_WHO_AM_I, LEN_WHO_AM_I)
        if len(who) != 1 or who[0] != WHO_AM_I_EXPECTED:
            actual = who[0] if who else None
            raise FG4ProtocolMismatch(
                f"WHO_AM_I mismatch: expected 0x{WHO_AM_I_EXPECTED:02X}, got {actual!r}"
            )

    # ------------------------------------------------------------------
    # Public API.
    # ------------------------------------------------------------------

    def set_offsets(self, x: float, y: float, z: float) -> None:
        """Set per-axis zero-field offsets in hertz (runtime calibration)."""
        self.offset_hz_x = float(x)
        self.offset_hz_y = float(y)
        self.offset_hz_z = float(z)

    def read(self) -> Reading:
        """Read all three axes plus temperature, converted to engineering units.

        Raises
        ------
        FG4NotReady
            If STATUS.data_ready == 0.
        FG4ChannelError
            If any per-axis error bit is set.
        """
        raw = self.read_raw()

        if not raw.status & STATUS_DATA_READY:
            raise FG4NotReady(f"STATUS=0x{raw.status:02X} (data_ready=0)")
        if raw.status & STATUS_X_ERR:
            raise FG4ChannelError("x")
        if raw.status & STATUS_Y_ERR:
            raise FG4ChannelError("y")
        if raw.status & STATUS_Z_ERR:
            raise FG4ChannelError("z")

        ref_clk_hz = raw.ref_clk_hz
        hz_x = period_counts_to_hz(raw.period_x, ref_clk_hz)
        hz_y = period_counts_to_hz(raw.period_y, ref_clk_hz)
        hz_z = period_counts_to_hz(raw.period_z, ref_clk_hz)

        x_nT = hz_to_nT(hz_x, self._sensitivity, self.offset_hz_x)
        y_nT = hz_to_nT(hz_y, self._sensitivity, self.offset_hz_y)
        z_nT = hz_to_nT(hz_z, self._sensitivity, self.offset_hz_z)

        return Reading(
            x_nT=x_nT,
            y_nT=y_nT,
            z_nT=z_nT,
            temp_c=self._temp_raw_to_c(raw.temp_raw),
            timestamp=raw.timestamp,
        )

    def read_raw(self) -> RawReading:
        """Read raw RP2040 register values without conversion (for diagnostics)."""
        status = self._read_register(REG_STATUS, LEN_STATUS)[0]
        ref_clk_hz = int.from_bytes(
            self._read_register(REG_REF_CLK_HZ, LEN_REF_CLK_HZ), "little"
        )
        period_x = int.from_bytes(self._read_register(REG_PERIOD_X, LEN_PERIOD), "little")
        period_y = int.from_bytes(self._read_register(REG_PERIOD_Y, LEN_PERIOD), "little")
        period_z = int.from_bytes(self._read_register(REG_PERIOD_Z, LEN_PERIOD), "little")
        temp_raw = int.from_bytes(self._read_register(REG_TEMP_RAW, LEN_TEMP_RAW), "little")

        return RawReading(
            status=status,
            ref_clk_hz=ref_clk_hz,
            period_x=period_x,
            period_y=period_y,
            period_z=period_z,
            temp_raw=temp_raw,
            timestamp=time.time(),
        )

    # ------------------------------------------------------------------
    # Internals.
    # ------------------------------------------------------------------

    def _temp_raw_to_c(self, temp_raw: int) -> float | None:
        """Convert raw NTC ADC counts to degrees Celsius.

        TODO: implement once Katherine confirms the NTC part number and we
        have the Steinhart-Hart / Beta-value. Until then this returns None
        and the temp_err STATUS bit is the source of truth for validity.
        """
        return None

    def _read_register(self, reg: int, length: int) -> bytes:
        """Read ``length`` bytes starting at register ``reg`` over I2C.

        The implementation does a register-address write followed by a read,
        using the ``writeto_then_readfrom`` method of the I2C object (this
        matches both ``busio.I2C`` and our ``FakeI2C`` test fixture).
        """
        out = bytes([reg])
        buf = bytearray(length)
        # TODO: this assumes the busio.I2C interface. If the firmware ends up
        # needing repeated-start vs stop semantics that differ from this, we
        # may need to switch to adafruit_bus_device.I2CDevice. Revisit once
        # RP2040 firmware is finalized.
        self._i2c.writeto_then_readfrom(self._address, out, buf)
        return bytes(buf)
