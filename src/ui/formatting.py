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


#: Maps stable HoldingValidationError codes (and "duplicate") to wording.
HOLDING_ERROR_TEXTS = {
    "symbol_invalid": "Symbol must end in .NS, .BO or -INR",
    "quantity_invalid": "Quantity must be a positive number with at most 8 decimals",
    "invested_invalid": "Amount must be greater than zero with at most 2 decimals",
    "name_too_long": "Name is too long (60 characters max)",
    "duplicate": "You already hold this symbol. Edit it instead",
    "price_check_failed": (
        "Could not reach the price service. Check your internet connection and try again"
    ),
    "no_inr_price": (
        "No INR price found for this symbol. Check the spelling; symbols priced in "
        "other currencies are not supported"
    ),
}


def holding_error_text(code: str) -> str:
    """Display wording for a holding-form error code from the service layer."""
    return HOLDING_ERROR_TEXTS.get(code, "That entry could not be saved. Please check the values.")
