"""Application-level error handling for the Finance Tracker."""

from decimal import Decimal
from typing import Optional


class FinanceTrackerError(Exception):
    """Base exception for the Finance Tracker."""


class ProviderError(FinanceTrackerError):
    """Raised when a market data provider cannot return quotes."""


class StorageError(FinanceTrackerError):
    """Raised when the storage layer fails."""


class ConfigError(FinanceTrackerError):
    """Raised when application configuration cannot be loaded or saved."""


class FinanceTrackerWarning(UserWarning):
    """Base warning for the Finance Tracker."""


def raise_if_negative(value: Decimal, name: str) -> None:
    """Raise ``FinanceTrackerError`` if ``value`` is negative."""
    if value < 0:
        raise FinanceTrackerError(f"{name} must be non-negative, got {value!r}")
