"""Shared pytest fixtures: a fake busio.I2C-shaped object backed by a register map."""

from __future__ import annotations

import pytest

from fg4.registers import (
    LEN_PERIOD,
    LEN_REF_CLK_HZ,
    LEN_STATUS,
    LEN_TEMP_RAW,
    LEN_VSUPPLY_MV,
    LEN_WHO_AM_I,
    REG_CONFIG,
    REG_PERIOD_X,
    REG_PERIOD_Y,
    REG_PERIOD_Z,
    REG_REF_CLK_HZ,
    REG_STATUS,
    REG_TEMP_RAW,
    REG_VSUPPLY_MV,
    REG_WHO_AM_I,
    STATUS_DATA_READY,
    WHO_AM_I_EXPECTED,
)


class FakeI2C:
    """A test double for busio.I2C, backed by a flat byte map.

    The driver only uses ``writeto_then_readfrom(address, out_buffer,
    in_buffer)``, so that's all this fake implements. We track every read in
    ``self.read_log`` so tests can assert what registers the driver touched.
    """

    def __init__(self, registers: dict[int, bytes], expected_address: int = 0x42) -> None:
        # Flatten the dict into a byte map for easy slicing.
        self._mem: dict[int, int] = {}
        for addr, data in registers.items():
            for i, b in enumerate(data):
                self._mem[addr + i] = b
        self.expected_address = expected_address
        self.read_log: list[tuple[int, int, int]] = []  # (address, reg, length)

    def writeto_then_readfrom(
        self, address: int, out_buffer: bytes, in_buffer: bytearray
    ) -> None:
        if address != self.expected_address:
            raise OSError(f"FakeI2C: unexpected address 0x{address:02X}")
        if len(out_buffer) != 1:
            raise AssertionError(
                f"FakeI2C expected 1-byte register address write, got {len(out_buffer)} bytes"
            )
        reg = out_buffer[0]
        length = len(in_buffer)
        self.read_log.append((address, reg, length))
        for i in range(length):
            in_buffer[i] = self._mem.get(reg + i, 0xFF)


def _u16_le(v: int) -> bytes:
    return v.to_bytes(2, "little")


def _u32_le(v: int) -> bytes:
    return v.to_bytes(4, "little")


def make_register_map(
    *,
    who_am_i: int = WHO_AM_I_EXPECTED,
    status: int = STATUS_DATA_READY,
    ref_clk_hz: int = 125_000_000,
    period_x: int = 2_000,
    period_y: int = 2_000,
    period_z: int = 2_000,
    temp_raw: int = 0,
    vsupply_mv: int = 5_000,
    config: int = 0,
) -> dict[int, bytes]:
    """Build a register-address -> bytes dict for FakeI2C."""
    return {
        REG_WHO_AM_I: bytes([who_am_i & 0xFF]) * LEN_WHO_AM_I,
        REG_STATUS: bytes([status & 0xFF]) * LEN_STATUS,
        REG_REF_CLK_HZ: _u32_le(ref_clk_hz)[:LEN_REF_CLK_HZ],
        REG_PERIOD_X: _u32_le(period_x)[:LEN_PERIOD],
        REG_PERIOD_Y: _u32_le(period_y)[:LEN_PERIOD],
        REG_PERIOD_Z: _u32_le(period_z)[:LEN_PERIOD],
        REG_TEMP_RAW: _u16_le(temp_raw)[:LEN_TEMP_RAW],
        REG_VSUPPLY_MV: _u16_le(vsupply_mv)[:LEN_VSUPPLY_MV],
        REG_CONFIG: bytes([config & 0xFF]),
    }


@pytest.fixture
def make_i2c():
    """Factory fixture: ``make_i2c(**overrides)`` returns a FakeI2C."""

    def _factory(**overrides) -> FakeI2C:
        regs = make_register_map(**overrides)
        return FakeI2C(regs)

    return _factory
