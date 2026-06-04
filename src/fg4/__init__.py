"""fg4 - Python driver for the FG-4 fluxgate magnetometer (Pi 5 RP1 PIO)."""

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
)
from fg4.registers import (
    DEFAULT_PIN_X,
    DEFAULT_PIN_Y,
    DEFAULT_PIN_Z,
    DEFAULT_REF_CLK_HZ,
    PROTOCOL_VERSION,
    SM_X,
    SM_Y,
    SM_Z,
)
from fg4.sensor import FG4Sensor, RawReading, Reading

__version__ = "0.2.0"

__all__ = [
    "DEFAULT_PIN_X",
    "DEFAULT_PIN_Y",
    "DEFAULT_PIN_Z",
    "DEFAULT_REF_CLK_HZ",
    "FG4ChannelError",
    "FG4Error",
    "FG4NotReady",
    "FG4Sensor",
    "MAX_FIELD_NT",
    "MAX_FREQ_HZ",
    "MIN_FREQ_HZ",
    "PROTOCOL_VERSION",
    "RawReading",
    "Reading",
    "SENSITIVITY_NT_PER_HZ",
    "SM_X",
    "SM_Y",
    "SM_Z",
    "__version__",
    "hz_to_nT",
    "period_counts_to_hz",
    "period_counts_to_nT",
    "validate_field_nT",
]
