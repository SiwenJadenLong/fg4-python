"""Exception hierarchy for the fg4 driver."""

from __future__ import annotations


class FG4Error(Exception):
    """Base class for all fg4 driver errors."""


class FG4NotReady(FG4Error):
    """Raised when the RP2040 STATUS register reports data_ready == 0."""


class FG4ProtocolMismatch(FG4Error):
    """Raised when WHO_AM_I does not match the expected value, indicating
    incompatible firmware on the RP2040 counter board.
    """


class FG4ChannelError(FG4Error):
    """Raised when a specific FG-4 channel (x, y, or z) reports an error
    via STATUS bits (timeout / no edges seen).
    """

    def __init__(self, channel: str, message: str | None = None) -> None:
        self.channel = channel
        super().__init__(message or f"FG-4 channel {channel!r} reported an error")
