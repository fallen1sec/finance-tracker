"""Tests for 6e-3a: row layout and dialog height."""

import flet as ft
import pytest

from src.models import AssetPosition, AssetType
from src.services.position_view import PositionView
from src.ui.add_holding_dialog import build_add_holding_dialog
from src.ui.dashboard import _position_row


def _view(pos, value=None, status="fresh", fetched_at=None):
    from datetime import datetime, timezone
    return PositionView(
        position=pos,
        price=Decimal("100") if value is not None else None,
        value=value,
        status=status,
        fetched_at=fetched_at or datetime.now(timezone.utc),
    )


def _find_all_rows(control):
    """Recursively find all ft.Row controls."""
    rows = []
    if isinstance(control, ft.Row):
        rows.append(control)
    for child in getattr(control, "controls", None) or []:
        rows.extend(_find_all_rows(child))
    content = getattr(control, "content", None)
    if content is not None and not isinstance(content, str):
        rows.extend(_find_all_rows(content))
    return rows


def _find_icon_buttons(control):
    """Recursively find all ft.IconButton controls."""
    buttons = []
    if isinstance(control, ft.IconButton):
        buttons.append(control)
    for child in getattr(control, "controls", None) or []:
        buttons.extend(_find_icon_buttons(child))
    content = getattr(control, "content", None)
    if content is not None and not isinstance(content, str):
        buttons.extend(_find_icon_buttons(content))
    return buttons


# ---- header Row structure


def test_stock_row_header_has_exactly_two_children():
    """The header Row (first row in the position container) has exactly two children."""
    pos = AssetPosition(
        id="RELIANCE.NS",
        asset_type=AssetType.STOCK,
        name="Reliance",
        invested_amount=Decimal("5000.00"),
        quantity=Decimal("10"),
    )
    view = _view(pos, value=Decimal("6000.00"))
    control = _position_row(view, on_edit_holding=lambda p: None, on_delete_holding=lambda p: None)

    rows = _find_all_rows(control)
    # First row is the header row
    header_row = rows[0]
    assert len(header_row.controls) == 2


def test_stock_row_right_group_contains_type_and_buttons():
    """The right-hand child of the header Row is a Row containing asset type + buttons."""
    pos = AssetPosition(
        id="RELIANCE.NS",
        asset_type=AssetType.STOCK,
        name="Reliance",
        invested_amount=Decimal("5000.00"),
        quantity=Decimal("10"),
    )
    view = _view(pos, value=Decimal("6000.00"))
    control = _position_row(view, on_edit_holding=lambda p: None, on_delete_holding=lambda p: None)

    rows = _find_all_rows(control)
    header_row = rows[0]
    # Right child should be a Row (the inner group)
    right_child = header_row.controls[1]
    assert isinstance(right_child, ft.Row)
    # That inner Row should contain: asset type text + edit button + delete button
    assert len(right_child.controls) == 3
    # First control is the asset type text
    assert isinstance(right_child.controls[0], ft.Text)
    assert right_child.controls[0].value == "Stock"
    # Next two are IconButtons
    assert isinstance(right_child.controls[1], ft.IconButton)
    assert right_child.controls[1].icon == ft.Icons.EDIT
    assert isinstance(right_child.controls[2], ft.IconButton)
    assert right_child.controls[2].icon == ft.Icons.DELETE


def test_crypto_row_right_group_contains_type_and_buttons():
    """Same layout for crypto rows."""
    pos = AssetPosition(
        id="BTC-INR",
        asset_type=AssetType.CRYPTO,
        name="Bitcoin",
        invested_amount=Decimal("5000.00"),
        quantity=Decimal("0.1"),
    )
    view = _view(pos, value=Decimal("6000.00"))
    control = _position_row(view, on_edit_holding=lambda p: None, on_delete_holding=lambda p: None)

    rows = _find_all_rows(control)
    header_row = rows[0]
    right_child = header_row.controls[1]
    assert isinstance(right_child, ft.Row)
    assert len(right_child.controls) == 3
    assert isinstance(right_child.controls[0], ft.Text)
    assert right_child.controls[0].value == "Crypto"
    assert isinstance(right_child.controls[1], ft.IconButton)
    assert right_child.controls[1].icon == ft.Icons.EDIT
    assert isinstance(right_child.controls[2], ft.IconButton)
    assert right_child.controls[2].icon == ft.Icons.DELETE


# ---- rows without buttons


def test_real_estate_row_no_buttons_renders():
    """Real estate row has no buttons but still renders with asset type in right group."""
    pos = AssetPosition(
        id="RE-001",
        asset_type=AssetType.REAL_ESTATE,
        name="Apartment",
        invested_amount=Decimal("50000.00"),
        current_value=Decimal("75000.00"),
    )
    view = _view(pos, value=Decimal("75000.00"))
    control = _position_row(view, on_edit_holding=lambda p: None, on_delete_holding=lambda p: None)

    rows = _find_all_rows(control)
    header_row = rows[0]
    assert len(header_row.controls) == 2
    right_child = header_row.controls[1]
    assert isinstance(right_child, ft.Row)
    # Only asset type text, no buttons
    assert len(right_child.controls) == 1
    assert isinstance(right_child.controls[0], ft.Text)
    assert right_child.controls[0].value == "Real Estate"
    # No IconButtons anywhere in this row
    buttons = _find_icon_buttons(control)
    assert len(buttons) == 0


def test_savings_row_no_buttons_renders():
    """Savings row has no buttons but still renders with asset type in right group."""
    pos = AssetPosition(
        id="SAV-001",
        asset_type=AssetType.SAVINGS,
        name="Emergency",
        invested_amount=Decimal("30000.00"),
        current_value=Decimal("30000.00"),
    )
    view = _view(pos, value=Decimal("30000.00"))
    control = _position_row(view, on_edit_holding=lambda p: None, on_delete_holding=lambda p: None)

    rows = _find_all_rows(control)
    header_row = rows[0]
    assert len(header_row.controls) == 2
    right_child = header_row.controls[1]
    assert isinstance(right_child, ft.Row)
    assert len(right_child.controls) == 1
    assert isinstance(right_child.controls[0], ft.Text)
    assert right_child.controls[0].value == "Savings"
    buttons = _find_icon_buttons(control)
    assert len(buttons) == 0


# ---- row with no callbacks


def test_row_with_no_callbacks_renders():
    """Row with no on_edit/on_delete callbacks renders without buttons."""
    pos = AssetPosition(
        id="RELIANCE.NS",
        asset_type=AssetType.STOCK,
        name="Reliance",
        invested_amount=Decimal("5000.00"),
        quantity=Decimal("10"),
    )
    view = _view(pos, value=Decimal("6000.00"))
    control = _position_row(view, on_edit_holding=None, on_delete_holding=None)

    rows = _find_all_rows(control)
    header_row = rows[0]
    assert len(header_row.controls) == 2
    right_child = header_row.controls[1]
    assert isinstance(right_child, ft.Row)
    # Only asset type text, no buttons
    assert len(right_child.controls) == 1
    assert isinstance(right_child.controls[0], ft.Text)
    assert right_child.controls[0].value == "Stock"
    buttons = _find_icon_buttons(control)
    assert len(buttons) == 0


# ---- add dialog content Column tight=True


def test_add_dialog_content_column_is_tight():
    """The add-holding dialog's content Column has tight=True."""
    async def unused_submit(*a):
        return None

    async def unused_saved():
        return None

    dialog = build_add_holding_dialog(unused_submit, unused_saved)
    assert dialog.content.tight is True


# ---- required import
from decimal import Decimal