"""Portfolio summary from PositionView objects."""

from dataclasses import dataclass, replace
from decimal import Decimal
from typing import List

from src import calculations
from src.calculations import ROUNDING
from src.services.position_view import PositionView


@dataclass(frozen=True)
class PortfolioSummary:
    """Aggregated portfolio summary with freshness metadata.

    Plain data only: display wording (notes, percentage labels) lives in
    the UI layer.
    """

    total_invested: Decimal
    total_value: Decimal
    total_pnl: Decimal
    excluded_count: int
    includes_stale: bool

    @property
    def pnl_percentage(self) -> Decimal | None:
        """P&L as a percentage of total invested, or None when nothing invested."""
        if self.total_invested == 0:
            return None
        return (self.total_pnl / self.total_invested * Decimal(100)).quantize(
            Decimal("0.1"), rounding=ROUNDING
        )


def summarize(views: List[PositionView]) -> PortfolioSummary:
    """Compute portfolio summary from PositionView objects.

    INCLUDED: fresh, stale, manual
    EXCLUDED: unavailable only (NOT manual)
    Excluded views contribute to neither total_invested nor total_value.
    """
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