"""Data models for the Finance Tracker."""

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Optional

from decimal import Decimal

from src.errors import FinanceTrackerError, raise_if_negative


class AssetType(str, Enum):
    """Categories of financial assets the tracker can hold."""

    STOCK = "stock"
    CRYPTO = "crypto"
    REAL_ESTATE = "real_estate"
    SAVINGS = "savings"


@dataclass
class AssetPosition:
    """A tracked financial position with invested and current values."""

    id: str
    asset_type: AssetType
    name: str
    invested_amount: Decimal
    current_value: Optional[Decimal] = None
    quantity: Optional[Decimal] = None

    def __post_init__(self) -> None:
        """Validate monetary values after construction."""
        raise_if_negative(self.invested_amount, "invested_amount")
        if self.current_value is not None:
            raise_if_negative(self.current_value, "current_value")
        if self.quantity is not None:
            if not self.quantity.is_finite() or self.quantity <= 0:
                raise FinanceTrackerError(
                    f"quantity must be a positive finite Decimal, got {self.quantity!r}"
                )

    @property
    def latest_value(self) -> Decimal:
        """Current value; falls back to the invested amount when unknown."""
        return self.invested_amount if self.current_value is None else self.current_value

    @property
    def total_return(self) -> Decimal:
        """Profit/loss of this position (current value minus invested amount)."""
        return self.latest_value - self.invested_amount


@dataclass
class Quote:
    """Latest market quote for a symbol."""

    symbol: str
    price: Decimal
    change: Decimal = Decimal("0.0")
    change_pct: Decimal = Decimal("0.0")
    timestamp: Optional[datetime] = None