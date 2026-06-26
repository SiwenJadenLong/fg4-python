"""PIO-side constants for the FG-4 driver.

This module replaces the previous I2C register map (an artifact of the
abandoned external-RP2040 architecture). Under the current design the
FG-4 outputs are read directly by three RP1 PIO state machines on a
Raspberry Pi 5, and there is no I2C transport at all.
"""

from __future__ import annotations

# Driver/protocol version. Bump in lockstep with ARCHITECTURE.md.
PROTOCOL_VERSION = "0.2.0"

# Default GPIO pin assignments (BCM numbering). Locked 2026-06-03.
DEFAULT_PIN_X = 17
DEFAULT_PIN_Y = 27
DEFAULT_PIN_Z = 22

# RP1 PIO has one PIO block with 4 state machines (SM 0..3). We claim
# three (one per axis). SM 3 is left free for future use (e.g. temp
# sensor frequency capture, sync output).
SM_X = 0
SM_Y = 1
SM_Z = 2

# Axis index -> human label, used by exception messages.
AXIS_LABELS = ("x", "y", "z")

# Default reference clock for the PIO state machine, in Hz. The RP1 PIO
# block can run up to ~200 MHz; 125 MHz matches the RP2040 sysclk and
# gives ~1000-2500 counts per FG-4 period at 50-120 kHz.
DEFAULT_REF_CLK_HZ = 100_000_000  # RP1 PIO clk_sys=200MHz, pio_capture = 2 PIO cyc/count

# Depth of each SM's RX FIFO in 32-bit words. RP1/RP2040 PIO spec.
FIFO_DEPTH_WORDS = 4

# Sentinel from the PIO program: `mov x, !null` loads X = 0xFFFFFFFF;
# host computes period_counts = INT32_MAX_PLUS_ONE - fifo_word - 1, but
# in practice we just do (0xFFFFFFFF - fifo_word).
PIO_COUNTER_START = 0xFFFFFFFF
