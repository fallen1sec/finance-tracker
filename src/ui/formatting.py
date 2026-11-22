"""Display wording for the Finance Tracker UI.

All user-facing sentences live here so the service layer stays free of
display logic.
"""

from decimal import Decimal


def excluded_holdings_note(excluded_count: int) -> str | None:
    """Wording for holdings excluded from totals, or None when none are excluded."""
    if excluded_count <= 0:
        return None
    if excluded_count == 1:
        return "1 holding has no price and is excluded from totals"
    return f"{excluded_count} holdings have no price and are excluded from totals"


def stale_totals_note() -> str:
    """Wording shown when totals include stale prices."""
    return "Totals include stale prices"


def pnl_percentage_label(percentage: Decimal | None) -> str | None:
    """P&L percentage label, or None when it should be hidden (zero invested)."""
    if percentage is None:
        return None
    return f"{percentage}% all-time"


def mock_prices_label() -> str:
    """Wording shown when the mock price provider is active."""
    return "MOCK PRICES (not real)"
