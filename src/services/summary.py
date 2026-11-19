"""Portfolio summary from PositionView objects."""

from dataclasses import dataclass, replace
from decimal import Decimal
from typing import List

from src import calculations
from src.services.position_view import PositionView


@dataclass(frozen=True)
class PortfolioSummary:
    """Aggregated portfolio summary with freshness metadata."""

    total_invested: Decimal
    total_value: Decimal
    total_pnl: Decimal
    excluded_count: int
    includes_stale: bool

    @property
    def pnl_percentage(self) -> str:
        if self.total_invested == 0:
            return "no positions yet"
        return f"{(self.total_pnl / self.total_invested * 100):.1f}% all-time"

    @property
    def notes(self) -> List[str]:
        notes = []
        if self.excluded_count > 0:
            notes.append(
                f"{self.excluded_count} holding{'s' if self.excluded_count > 1 else ''} "
                f"have no price and are excluded from totals"
            )
        if self.includes_stale:
            notes.append("Totals include stale prices")
        return notes


def summarize(views: List["PositionView"]) -> PortfolioSummary:
    """Compute portfolio summary from PositionView objects.

    INCLUDED: fresh, stale, manual
    EXCLUDED: unavailable only (NOT manual)
    Excluded views contribute to neither total_invested nor total_value.
    """
    from src.services.position_view import PositionView

    priced_views = [v for v in views if v.has_price()]
    unavailable_count = len(views) - len(priced_views)

    # Build temporary AssetPosition objects with current_value = view.value for totals
    temp_positions = [
        replace(v.position, current_value=v.value)
        for v in priced_views
    ]

    portfolio = calculations.portfolio_summary(temp_positions)

    includes_stale = any(v.status == "stale" for v in priced_views)

    return PortfolioSummary(
        total_invested=portfolio["total_invested"],
        total_value=portfolio["total_value"],
        total_pnl=portfolio["total_pnl"],
        excluded_count=unavailable_count,
        includes_stale=includes_stale,
    )