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
    "save_failed": "Could not save. Nothing was added",
    "unexpected_error": "Something went wrong. Nothing was saved",
    "not_found": "This holding no longer exists",
    "not_editable": "This type of holding cannot be edited yet",
}


def holding_error_text(code: str) -> str:
    """Display wording for a holding-form error code from the service layer."""
    return HOLDING_ERROR_TEXTS.get(code, "That entry could not be saved. Please check the values.")


# ---- add-holding dialog wording


def add_holding_button_label() -> str:
    """Header button that opens the add-holding dialog."""
    return "Add holding"


def add_holding_dialog_title() -> str:
    """Title of the add-holding dialog."""
    return "Add holding"


def symbol_field_label() -> str:
    return "Symbol (e.g. RELIANCE.NS)"


def quantity_field_label() -> str:
    return "Quantity"


def invested_field_label() -> str:
    return "Amount invested (₹)"


def name_field_label() -> str:
    return "Name (optional)"


def save_button_label() -> str:
    return "Save"


def cancel_button_label() -> str:
    return "Cancel"


def checking_price_label() -> str:
    """Shown while the price check for a new holding is running."""
    return "Checking price..."


def config_error_text(message: str) -> str:
    """Warning text shown when the config file has a problem."""
    return f"{message} Using default settings. Your config file was left unchanged."


# ---- edit-holding dialog wording


def edit_holding_dialog_title() -> str:
    """Title of the edit-holding dialog."""
    return "Edit holding"


def edit_button_label() -> str:
    """Tooltip/label for the edit button in the position row."""
    return "Edit"


def edit_button_tooltip() -> str:
    return "Edit this holding"


# ---- delete-holding dialog wording


def delete_holding_dialog_title() -> str:
    """Title of the delete-holding dialog."""
    return "Delete holding"


def delete_confirmation_text() -> str:
    """Confirmation sentence shown in the delete dialog."""
    return "This removes the holding from your portfolio. Past daily snapshots are not changed."


def delete_button_label() -> str:
    """Label for the delete button in the dialog."""
    return "Delete"


def delete_button_tooltip() -> str:
    return "Delete this holding"


def deleting_label() -> str:
    """State label shown while delete is running."""
    return "Deleting..."


# ---- chart wording


def allocation_chart_title() -> str:
    """Title for the allocation donut chart."""
    return "Allocation by Type"


def pnl_chart_title() -> str:
    """Title for the P&L bar chart."""
    return "P&L by Holding"


def no_priced_holdings_text() -> str:
    """Text shown when there are no priced holdings to chart."""
    return "No priced holdings to chart yet"


def holdings_without_price_note(count: int) -> str:
    """Note shown when some holdings are excluded from charts due to missing prices."""
    if count <= 0:
        return ""
    if count == 1:
        return "1 holding without a price is not shown"
    return f"{count} holdings without a price are not shown"


def asset_type_display_name(asset_type) -> str:
    """Display name for an asset type."""
    return asset_type.value.replace("_", " ").title()
