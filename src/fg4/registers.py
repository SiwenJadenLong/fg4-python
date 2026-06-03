"""Symbolic constants mirroring PROTOCOL.md.

This module is the single source of truth (alongside PROTOCOL.md) for the
RP2040 counter firmware's I2C register map.
"""

from __future__ import annotations

# Bump this in lockstep with PROTOCOL.md. Driver and firmware must agree.
PROTOCOL_VERSION = "0.1.0"

# WHO_AM_I expected value.
WHO_AM_I_EXPECTED = 0xF4

# Default I2C address of the RP2040 counter board. Placeholder until firmware
# pins it down.
DEFAULT_I2C_ADDRESS = 0x42

# Register addresses (see PROTOCOL.md for byte order, size, and semantics).
REG_WHO_AM_I = 0x00
REG_STATUS = 0x01
REG_REF_CLK_HZ = 0x02  # u32 LE
REG_PERIOD_X = 0x06  # u32 LE
REG_PERIOD_Y = 0x0A  # u32 LE
REG_PERIOD_Z = 0x0E  # u32 LE
REG_TEMP_RAW = 0x12  # u16 LE
REG_VSUPPLY_MV = 0x14  # u16 LE
REG_CONFIG = 0x16  # u8

# Field lengths in bytes.
LEN_WHO_AM_I = 1
LEN_STATUS = 1
LEN_REF_CLK_HZ = 4
LEN_PERIOD = 4
LEN_TEMP_RAW = 2
LEN_VSUPPLY_MV = 2
LEN_CONFIG = 1

# STATUS register bit masks.
STATUS_DATA_READY = 1 << 0
STATUS_X_ERR = 1 << 1
STATUS_Y_ERR = 1 << 2
STATUS_Z_ERR = 1 << 3
STATUS_TEMP_ERR = 1 << 4
STATUS_VSUPPLY_WARNING = 1 << 7
