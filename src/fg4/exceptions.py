"""Exception hierarchy for the fg4 driver."""

from __future__ import annotations


class FG4Error(Exception):
    """Base class for all fg4 driver errors."""


class FG4NotReady(FG4Error):
    """Raised when a PIO state machine has not yet captured a full period
    (FIFO empty / count of zero) and a reading cannot be returned.
    """


class FG4ChannelError(FG4Error):
    """Raised when a specific FG-4 axis (x, y, or z) reports an error
    (e.g. saturated counter, no edges seen within the timeout window).
    """

    def __init__(self, channel: str, message: str | None = None) -> None:
        self.channel = channel
        super().__init__(message or f"FG-4 channel {channel!r} reported an error")
