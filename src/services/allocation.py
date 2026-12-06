"""Allocation and P&L computations for charts.

Pure computation functions: no Flet, no UI imports, no I/O.
"""

from decimal import Decimal
from typing import List, Tuple

from src.models import AssetType
from src.services.position_view import PositionView


def allocation_by_type(views: List[PositionView]) -> List[Tuple[AssetType, Decimal]]:
    """Sum of view.value per asset type for views that have a price.

    Only includes views where has_price() is True. Drops zero totals.
    Sorted by value descending.
    """
    priced_views = [v for v in views if v.has_price()]
    if not priced_views:
        return []

    totals: dict[AssetType, Decimal] = {}
    for v in priced_views:
        if v.value is not None and v.value > 0:
            totals[v.position.asset_type] = totals.get(v.position.asset_type, Decimal("0")) + v.value

    # Filter out zero/negative and sort by value descending
    result = [(at, val) for at, val in totals.items() if val > 0]
    result.sort(key=lambda x: x[1], reverse=True)
    return result


def pnl_by_holding(
    views: List[PositionView],
    asset_types: Tuple[AssetType, ...] | None = None,
) -> List[Tuple[str, Decimal]]:
    """P&L per holding for views that have a price.

    Returns list of (name, value - invested_amount).
    Only includes views where has_price() is True.
    When asset_types is given, only views whose position asset_type is in it are included.
    Sorted by P&L descending.
    """
    priced_views = [v for v in views if v.has_price()]
    if asset_types is not None:
        priced_views = [v for v in priced_views if v.position.asset_type in asset_types]
    if not priced_views:
        return []

    pnl_list = []
    for v in priced_views:
        if v.value is not None:
            pnl = v.value - v.position.invested_amount
            pnl_list.append((v.position.name, pnl))

    pnl_list.sort(key=lambda x: x[1], reverse=True)
    return pnl_list