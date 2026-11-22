"""PositionView: display-time data for a single holding."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Literal, Optional

from src.models import AssetPosition


@dataclass(frozen=True)
class PositionView:
    """A position with its display-time price and freshness metadata."""

    position: AssetPosition
    price: Optional[Decimal]
    value: Optional[Decimal]
    fetched_at: Optional[datetime]
    status: Literal["fresh", "stale", "unavailable", "manual"]

    def has_price(self) -> bool:
        """Return True if this view has a usable price (fresh, stale or manual)
        and a value is present."""
        return self.status in ("fresh", "stale", "manual") and self.value is not None