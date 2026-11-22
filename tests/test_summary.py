"""Tests for portfolio summary with PositionView objects."""

from datetime import datetime, timezone
from decimal import Decimal

import pytest

from src.services.position_view import PositionView
from src.services.summary import summarize
from src.models import AssetPosition, AssetType


def _make_view(
    asset_type: AssetType = AssetType.STOCK,
    status: str = "fresh",
    price: str | None = "123.45",
    fetched_at: str | None = None,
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
    if status == "manual":
        # Manual assets use current_value or invested_amount as value
        value = Decimal(current_value) if current_value else Decimal(invested_amount)
        price_dec = None
    else:
        value = Decimal(price) * Decimal(quantity) if price and quantity else None
    return PositionView(
        position=pos,
        price=price_dec,
        value=value,
        fetched_at=fetched,
        status=status
    )


def test_summarize_fresh():
    """Fresh price included in totals."""
    view = _make_view(status="fresh", price="123.45", fetched_at="2026-01-15T10:30:00+05:30", quantity="10", invested_amount="1000")
    summary = summarize([view])
    assert summary.total_invested == 1000
    assert summary.total_value == 1234.50  # 10 * 123.45
    assert summary.total_pnl == 234.50
    assert summary.excluded_count == 0
    assert summary.includes_stale is False


def test_summarize_stale():
    """Stale price included in totals with includes_stale=True."""
    view = _make_view(status="stale", price="123.45", fetched_at="2026-01-15T10:30:00+05:30", quantity="10", invested_amount="1000")
    summary = summarize([view])
    assert summary.total_invested == 1000
    assert summary.total_value == 1234.50
    assert summary.includes_stale is True


def test_summarize_manual_with_current_value():
    """Manual asset with current_value counted at current_value."""
    view = _make_view(asset_type=AssetType.SAVINGS, status="manual", price=None, quantity=None, current_value="600", invested_amount="500")
    summary = summarize([view])
    assert summary.total_invested == 500
    assert summary.total_value == 600
    assert summary.excluded_count == 0
    assert summary.includes_stale is False


def test_summarize_manual_without_current_value():
    """Manual asset without current_value counted at invested_amount."""
    view = _make_view(asset_type=AssetType.REAL_ESTATE, status="manual", price=None, quantity=None, current_value=None, invested_amount="500")
    summary = summarize([view])
    assert summary.total_invested == 500
    assert summary.total_value == 500
    assert summary.excluded_count == 0
    assert summary.includes_stale is False


def test_summarize_unavailable_excluded():
    """Unavailable position excluded from totals."""
    fresh = _make_view(status="fresh", price="123.45", fetched_at="2026-01-15T10:30:00+05:30", quantity="10", invested_amount="1000")
    unavailable = _make_view(status="unavailable", price=None, quantity=None, invested_amount="5000")
    summary = summarize([fresh, unavailable])
    assert summary.total_invested == 1000  # 5000 excluded
    assert summary.total_value == 1234.50
    assert summary.excluded_count == 1
    assert summary.includes_stale is False


def test_summarize_stale_includes_stale_true():
    """Stale in mix -> includes_stale True."""
    fresh = _make_view(status="fresh", price="100.00", fetched_at="2026-01-15T10:30:00+05:30", quantity="10", invested_amount="1000")
    stale = _make_view(status="stale", price="200.00", fetched_at="2026-01-15T08:00:00+05:30", quantity="5", invested_amount="500")
    summary = summarize([fresh, stale])
    assert summary.includes_stale is True


def test_summarize_fresh_and_manual_only_includes_stale_false():
    """Fresh + manual only -> includes_stale False."""
    fresh = _make_view(status="fresh", price="100.00", fetched_at="2026-01-15T10:30:00+05:30", quantity="10", invested_amount="1000")
    manual = _make_view(asset_type=AssetType.SAVINGS, status="manual", price=None, quantity=None, current_value="600", invested_amount="500")
    summary = summarize([fresh, manual])
    assert summary.includes_stale is False


def test_summarize_empty_list():
    """Empty list returns zeros and no crash."""
    summary = summarize([])
    assert summary.total_invested == 0
    assert summary.total_value == 0
    assert summary.total_pnl == 0
    assert summary.excluded_count == 0
    assert summary.includes_stale is False


def test_summarize_mixed_all_statuses():
    """Mixed fresh, stale, manual, unavailable all handled correctly."""
    fresh = _make_view(status="fresh", price="123.45", fetched_at="2026-01-15T10:30:00+05:30", quantity="10", invested_amount="1000")
    stale = _make_view(status="stale", price="200.00", fetched_at="2026-01-15T08:00:00+05:30", quantity="5", invested_amount="500")
    manual = _make_view(asset_type=AssetType.SAVINGS, status="manual", price=None, quantity=None, current_value="600", invested_amount="500")
    unavailable = _make_view(status="unavailable", price=None, quantity=None, invested_amount="5000")

    summary = summarize([fresh, stale, manual, unavailable])

    # Fresh: 1000 invested, 1234.50 value (10 * 123.45)
    # Stale: 500 invested, 1000 value (5 * 200)
    # Manual: 500 invested, 600 value
    # Unavailable: 5000 invested -> EXCLUDED
    assert summary.total_invested == 1000 + 500 + 500  # 2000 (5000 excluded)
    assert summary.total_value == 1234.50 + 1000 + 600  # 2834.50
    assert summary.excluded_count == 1
    assert summary.includes_stale is True


def test_summarize_pnl_percentage_hidden_when_zero_invested():
    """P&L percentage is None when total_invested is 0 (hidden in UI)."""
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
        fetched_at=None,
        status="fresh",
    )
    summary = summarize([view])
    assert summary.total_invested == 0
    assert summary.total_value == 100
    assert summary.pnl_percentage is None


def test_summarize_pnl_percentage_is_decimal():
    """P&L percentage is a Decimal rounded with ROUNDING, not a wording string."""
    view = _make_view(
        status="fresh",
        price="123.45",
        fetched_at="2026-01-15T10:30:00+05:30",
        quantity="10",
        invested_amount="1000",
    )
    summary = summarize([view])
    # P&L 234.50 on 1000 invested -> 23.45% -> 23.5 with ROUNDING at 0.1
    assert isinstance(summary.pnl_percentage, Decimal)
    assert summary.pnl_percentage == Decimal("23.5")