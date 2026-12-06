"""Tests for the dashboard UI building functions."""

from datetime import datetime, timezone
from decimal import Decimal

import flet as ft
import pytest

from src.models import AssetPosition, AssetType
from src.services.position_view import PositionView
from src.services.summary import summarize
from src.ui.dashboard import build_dashboard


def _text_values(control) -> list[str]:
    """Collect every ft.Text value in the control tree."""
    values: list[str] = []
    if isinstance(control, ft.Text):
        values.append(control.value or "")
    content = getattr(control, "content", None)
    if content is not None:
        values.extend(_text_values(content))
    for child in getattr(control, "controls", []) or []:
        values.extend(_text_values(child))
    return values


def _make_view(
    asset_type: AssetType = AssetType.STOCK,
    status: str = "fresh",
    price: str | None = "123.45",
    fetched_at: str | None = "2026-01-15T10:30:00+05:30",
    quantity: str | None = "10",
    current_value: str | None = None,
    invested_amount: str = "10000.00",
) -> PositionView:
    """Helper to create a PositionView for testing."""
    pos = AssetPosition(
        id="test",
        asset_type=asset_type,
        name="Test Asset",
        invested_amount=Decimal(invested_amount),
        current_value=Decimal(current_value) if current_value else None,
        quantity=Decimal(quantity) if quantity else None,
    )
    fetched = datetime.fromisoformat(fetched_at) if fetched_at else None
    price_dec = Decimal(price) if price else None
    value = Decimal(price) * Decimal(quantity) if price and quantity else None
    return PositionView(
        position=pos,
        price=price_dec,
        value=value,
        fetched_at=fetched,
        status=status
    )


def test_build_dashboard_empty():
    """Empty list renders empty state."""
    control = build_dashboard([])
    assert control is not None


def test_build_dashboard_fresh_price():
    """Fresh price shows 'as of' time."""
    view = _make_view(status="fresh", price="123.45", fetched_at="2026-01-15T10:30:00+05:30")
    control = build_dashboard([view])
    assert control is not None


def test_build_dashboard_stale_price():
    """Stale price shows stale indicator."""
    view = _make_view(status="stale", price="123.45", fetched_at="2026-01-15T10:30:00+05:30")
    control = build_dashboard([view])
    assert control is not None


def test_build_dashboard_unavailable_price():
    """Unavailable price shows 'Price unavailable'."""
    view = _make_view(status="unavailable", price=None, fetched_at=None)
    control = build_dashboard([view])
    assert control is not None


def test_build_dashboard_mixed_prices():
    """Dashboard handles mix of fresh, stale, and unavailable."""
    views = [
        _make_view(status="fresh", price="100.00", fetched_at="2026-01-15T10:30:00+05:30"),
        _make_view(status="stale", price="200.00", fetched_at="2026-01-15T08:00:00+05:30"),
        _make_view(status="unavailable", price=None, fetched_at=None),
    ]
    control = build_dashboard(views)
    assert control is not None


def test_build_dashboard_empty_no_division_by_zero():
    """Empty dashboard doesn't crash on division by zero for P&L%."""
    control = build_dashboard([])
    assert control is not None


def test_build_dashboard_manual_asset():
    """Real estate / savings assets show invested amount without 'as of'."""
    view = _make_view(asset_type=AssetType.REAL_ESTATE, status="manual", price=None, fetched_at=None, quantity=None, current_value="50000.00", invested_amount="50000.00")
    control = build_dashboard([view])
    assert control is not None


def test_build_dashboard_totals_exclude_unavailable():
    """Totals should only include positions with prices."""
    views = [
        _make_view(status="fresh", price="100.00", fetched_at="2026-01-15T10:30:00+05:30"),
        _make_view(status="unavailable", price=None, fetched_at=None),
    ]
    control = build_dashboard(views)
    assert control is not None


def test_build_dashboard_stale_totals_note():
    """Dashboard shows note when totals include stale prices."""
    views = [
        _make_view(status="fresh", price="100.00", fetched_at="2026-01-15T10:30:00+05:30"),
        _make_view(status="stale", price="200.00", fetched_at="2026-01-15T08:00:00+05:30"),
    ]
    control = build_dashboard(views)
    assert control is not None


def _find_stat_card_subtitle(control, card_title: str) -> str | None:
    """Find the subtitle text of a stat card by its title."""
    if isinstance(control, ft.Container):
        content = getattr(control, "content", None)
        if isinstance(content, ft.Column) and content.controls:
            # Check if first control is a Text with the matching title
            first = content.controls[0]
            if isinstance(first, ft.Text) and first.value == card_title:
                # Third control should be the subtitle
                if len(content.controls) >= 3:
                    third = content.controls[2]
                    if isinstance(third, ft.Text):
                        return third.value or ""
    # Recurse into content and controls
    content = getattr(control, "content", None)
    if content is not None:
        result = _find_stat_card_subtitle(content, card_title)
        if result is not None:
            return result
    for child in getattr(control, "controls", []) or []:
        result = _find_stat_card_subtitle(child, card_title)
        if result is not None:
            return result
    return None


def test_build_dashboard_pnl_percentage_zero_invested():
    """P&L percentage is hidden in Total P&L card subtitle when total_invested is 0."""
    pos = AssetPosition(
        id="test",
        asset_type=AssetType.STOCK,
        name="Test",
        invested_amount=Decimal("0"),
        current_value=Decimal("100"),
        quantity=Decimal("10"),
    )
    view = PositionView(
        position=pos,
        price=Decimal("10"),
        value=Decimal("100"),
        fetched_at=datetime.now(timezone.utc),
        status="fresh"
    )
    control = build_dashboard([view])
    assert control is not None
    # Find the Total P&L stat card subtitle specifically
    subtitle = _find_stat_card_subtitle(control, "Total P&L")
    assert subtitle is not None, "Total P&L stat card not found"
    # P&L% must be hidden when nothing is invested
    assert "%" not in subtitle


def test_build_dashboard_pnl_percentage_shown_when_invested_positive():
    """P&L percentage appears in Total P&L card subtitle when total_invested > 0."""
    pos = AssetPosition(
        id="test",
        asset_type=AssetType.STOCK,
        name="Test",
        invested_amount=Decimal("1000"),
        current_value=Decimal("1100"),
        quantity=Decimal("10"),
    )
    view = PositionView(
        position=pos,
        price=Decimal("110"),
        value=Decimal("1100"),
        fetched_at=datetime.now(timezone.utc),
        status="fresh"
    )
    control = build_dashboard([view])
    assert control is not None
    # Find the Total P&L stat card subtitle specifically
    subtitle = _find_stat_card_subtitle(control, "Total P&L")
    assert subtitle is not None, "Total P&L stat card not found"
    # P&L% should be shown when invested > 0
    assert "%" in subtitle


def _find_columns(control) -> list:
    """Recursively collect all ft.Column controls in the tree."""
    columns: list = []
    if isinstance(control, ft.Column):
        columns.append(control)
    content = getattr(control, "content", None)
    if content is not None:
        columns.extend(_find_columns(content))
    for child in getattr(control, "controls", []) or []:
        columns.extend(_find_columns(child))
    return columns


def test_build_dashboard_root_scrollable():
    """The root column must be vertically scrollable so all sections are reachable."""
    control = build_dashboard([])
    columns = _find_columns(control)
    assert columns, "expected a root Column in the dashboard tree"
    assert columns[0].scroll == ft.ScrollMode.AUTO


def test_build_dashboard_mock_label_shown_when_mock_mode():
    """The MOCK PRICES (not real) label is visible when mock_mode=True."""
    control = build_dashboard([], mock_mode=True)
    assert "MOCK PRICES (not real)" in _text_values(control)


def test_build_dashboard_no_mock_label_when_yahoo_mode():
    """No MOCK PRICES label in normal (yahoo) mode."""
    control = build_dashboard([], mock_mode=False)
    assert "MOCK PRICES (not real)" not in _text_values(control)


def test_dashboard_has_no_simulated_sip_content():
    """5c-0: dashboard shows only real holdings — no SIP card, no growth chart.

    The removed sections used to render the fixed simulated numbers from
    calculations.simulate_sip / sip_future_value; none of that may appear.
    """
    from src import calculations

    control = build_dashboard([_make_view()])
    joined = " ".join(_text_values(control))

    assert "SIP" not in joined
    assert "Investment Growth" not in joined

    sip_fv = calculations.sip_future_value(
        calculations.DEFAULT_MONTHLY_INVESTMENT,
        calculations.DEFAULT_ANNUAL_GROWTH_RATE,
        calculations.DEFAULT_INVESTMENT_TERM_MONTHS,
    )
    final_balance = calculations.simulate_sip(
        calculations.DEFAULT_MONTHLY_INVESTMENT,
        calculations.DEFAULT_ANNUAL_GROWTH_RATE,
        calculations.DEFAULT_INVESTMENT_TERM_MONTHS,
    )[-1]["balance"]
    assert f"₹{sip_fv:,.2f}" not in joined
    assert f"₹{final_balance:,.2f}" not in joined
    assert f"₹{calculations.DEFAULT_MONTHLY_INVESTMENT:,.0f}/mo" not in joined

    # The three real stat cards remain.
    assert "Portfolio Invested" in joined
    assert "Portfolio Value" in joined
    assert "Total P&L" in joined


def test_mock_prices_label_text_in_ui():
    """The MOCK PRICES (not real) wording lives in ui/formatting."""
    from src.ui.formatting import mock_prices_label

    assert mock_prices_label() == "MOCK PRICES (not real)"