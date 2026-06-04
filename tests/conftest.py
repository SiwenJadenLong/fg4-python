"""Shared pytest fixtures for the FG-4 driver (PIO/mock-mode test path)."""

from __future__ import annotations

import pytest

from fg4 import FG4Sensor


@pytest.fixture
def make_sensor():
    """Factory fixture: ``make_sensor(**kwargs)`` returns a mock-mode FG4Sensor.

    The returned sensor is constructed with ``mock=True`` so no PIO / PIOlib
    initialization is attempted, and tests can inject synthetic period counts
    with :meth:`FG4Sensor._inject_mock_period`.
    """

    def _factory(**overrides) -> FG4Sensor:
        overrides.setdefault("ref_clk_hz", 125_000_000)
        return FG4Sensor(mock=True, **overrides)

    return _factory
