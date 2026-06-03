"""fg4 - Python driver for the FG-4 fluxgate magnetometer (via RP2040 over I2C)."""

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
from fg4.exceptions import (
    FG4ChannelError,
    FG4Error,
    FG4NotReady,
    FG4ProtocolMismatch,
)
from fg4.registers import PROTOCOL_VERSION
from fg4.sensor import FG4Sensor, RawReading, Reading

__version__ = "0.1.0"

__all__ = [
    "FG4ChannelError",
    "FG4Error",
    "FG4NotReady",
    "FG4ProtocolMismatch",
    "FG4Sensor",
    "MAX_FIELD_NT",
    "MAX_FREQ_HZ",
    "MIN_FREQ_HZ",
    "PROTOCOL_VERSION",
    "RawReading",
    "Reading",
    "SENSITIVITY_NT_PER_HZ",
    "__version__",
    "hz_to_nT",
    "period_counts_to_hz",
    "period_counts_to_nT",
    "validate_field_nT",
]
