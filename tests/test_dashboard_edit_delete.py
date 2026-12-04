"""Tests for 6e-2: dashboard edit/delete buttons visibility."""

from datetime import datetime, timezone
from decimal import Decimal

import flet as ft
import pytest

from src.models import AssetPosition, AssetType
from src.services.position_view import PositionView
from src.ui.dashboard import build_dashboard, build_positions_list


def _view(pos, value=None, status="fresh", fetched_at=None):
    return PositionView(
        position=pos,
        price=Decimal("100") if value is not None else None,
        value=value,
        status=status,
        fetched_at=fetched_at or datetime.now(timezone.utc),
    )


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


def _count_edit_delete_buttons(views, on_edit=None, on_delete=None):
    """Build positions list and count edit/delete buttons."""
    control = build_positions_list(views, on_edit_holding=on_edit, on_delete_holding=on_delete)
    buttons = _find_icon_buttons(control)
    edit_count = sum(1 for b in buttons if b.icon == ft.Icons.EDIT)
    delete_count = sum(1 for b in buttons if b.icon == ft.Icons.DELETE)
    return edit_count, delete_count


# ---- stock and crypto rows have both buttons when callbacks given


def test_stock_row_has_both_buttons_when_callbacks_given():
    pos = AssetPosition(
        id="RELIANCE.NS",
        asset_type=AssetType.STOCK,
        name="Reliance",
        invested_amount=Decimal("5000.00"),
        quantity=Decimal("10"),
    )
    views = [_view(pos)]
    edit_count, delete_count = _count_edit_delete_buttons(views, on_edit=lambda p: None, on_delete=lambda p: None)
    assert edit_count == 1
    assert delete_count == 1


def test_crypto_row_has_both_buttons_when_callbacks_given():
    pos = AssetPosition(
        id="BTC-INR",
        asset_type=AssetType.CRYPTO,
        name="Bitcoin",
        invested_amount=Decimal("5000.00"),
        quantity=Decimal("0.1"),
    )
    views = [_view(pos)]
    edit_count, delete_count = _count_edit_delete_buttons(views, on_edit=lambda p: None, on_delete=lambda p: None)
    assert edit_count == 1
    assert delete_count == 1


# ---- real_estate and savings rows have none


def test_real_estate_row_has_no_buttons_when_callbacks_given():
    pos = AssetPosition(
        id="RE-001",
        asset_type=AssetType.REAL_ESTATE,
        name="Apartment",
        invested_amount=Decimal("50000.00"),
        current_value=Decimal("75000.00"),
    )
    views = [_view(pos)]
    edit_count, delete_count = _count_edit_delete_buttons(views, on_edit=lambda p: None, on_delete=lambda p: None)
    assert edit_count == 0
    assert delete_count == 0


def test_savings_row_has_no_buttons_when_callbacks_given():
    pos = AssetPosition(
        id="SAV-001",
        asset_type=AssetType.SAVINGS,
        name="Emergency",
        invested_amount=Decimal("30000.00"),
        current_value=Decimal("30000.00"),
    )
    views = [_view(pos)]
    edit_count, delete_count = _count_edit_delete_buttons(views, on_edit=lambda p: None, on_delete=lambda p: None)
    assert edit_count == 0
    assert delete_count == 0


# ---- with no callbacks no buttons at all


def test_no_callbacks_means_no_buttons_even_for_stock():
    pos = AssetPosition(
        id="RELIANCE.NS",
        asset_type=AssetType.STOCK,
        name="Reliance",
        invested_amount=Decimal("5000.00"),
        quantity=Decimal("10"),
    )
    views = [_view(pos)]
    edit_count, delete_count = _count_edit_delete_buttons(views, on_edit=None, on_delete=None)
    assert edit_count == 0
    assert delete_count == 0


def test_only_edit_callback_no_delete_buttons():
    pos = AssetPosition(
        id="RELIANCE.NS",
        asset_type=AssetType.STOCK,
        name="Reliance",
        invested_amount=Decimal("5000.00"),
        quantity=Decimal("10"),
    )
    views = [_view(pos)]
    edit_count, delete_count = _count_edit_delete_buttons(views, on_edit=lambda p: None, on_delete=None)
    assert edit_count == 1
    assert delete_count == 0


def test_only_delete_callback_no_edit_buttons():
    pos = AssetPosition(
        id="RELIANCE.NS",
        asset_type=AssetType.STOCK,
        name="Reliance",
        invested_amount=Decimal("5000.00"),
        quantity=Decimal("10"),
    )
    views = [_view(pos)]
    edit_count, delete_count = _count_edit_delete_buttons(views, on_edit=None, on_delete=lambda p: None)
    assert edit_count == 0
    assert delete_count == 1


# ---- multiple positions


def test_mixed_positions_only_stock_crypto_have_buttons():
    pos1 = AssetPosition(id="RELIANCE.NS", asset_type=AssetType.STOCK, name="Reliance", invested_amount=Decimal("5000"), quantity=Decimal("10"))
    pos2 = AssetPosition(id="BTC-INR", asset_type=AssetType.CRYPTO, name="Bitcoin", invested_amount=Decimal("5000"), quantity=Decimal("0.1"))
    pos3 = AssetPosition(id="RE-001", asset_type=AssetType.REAL_ESTATE, name="Apartment", invested_amount=Decimal("50000"), current_value=Decimal("75000"))
    pos4 = AssetPosition(id="SAV-001", asset_type=AssetType.SAVINGS, name="Emergency", invested_amount=Decimal("30000"), current_value=Decimal("30000"))
    views = [_view(pos1), _view(pos2), _view(pos3), _view(pos4)]
    edit_count, delete_count = _count_edit_delete_buttons(views, on_edit=lambda p: None, on_delete=lambda p: None)
    assert edit_count == 2  # only stock and crypto
    assert delete_count == 2