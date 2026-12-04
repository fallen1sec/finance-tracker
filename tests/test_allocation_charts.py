"""Tests for 7a: allocation donut and P&L bar chart."""

import pytest
from decimal import Decimal
from datetime import datetime, timezone

from src.models import AssetPosition, AssetType
from src.services.allocation import allocation_by_type, pnl_by_holding
from src.services.position_view import PositionView


def _view(pos, value=None, status="fresh", fetched_at=None, price=None):
    """Create a PositionView for testing."""
    return PositionView(
        position=pos,
        price=price or (Decimal("100") if value is not None else None),
        value=value,
        status=status,
        fetched_at=fetched_at or datetime.now(timezone.utc),
    )


# ---- allocation_by_type tests


def test_allocation_by_type_sums_equal_summary_total_value():
    """Allocation sums equal summary.total_value for priced views."""
    from src.services.summary import summarize

    pos1 = AssetPosition(id="RELIANCE.NS", asset_type=AssetType.STOCK, name="Reliance",
                         invested_amount=Decimal("5000"), quantity=Decimal("10"))
    pos2 = AssetPosition(id="TCS.NS", asset_type=AssetType.STOCK, name="TCS",
                         invested_amount=Decimal("3000"), quantity=Decimal("5"))
    pos3 = AssetPosition(id="BTC-INR", asset_type=AssetType.CRYPTO, name="Bitcoin",
                         invested_amount=Decimal("2000"), quantity=Decimal("0.1"))
    pos4 = AssetPosition(id="RE-001", asset_type=AssetType.REAL_ESTATE, name="Apartment",
                         invested_amount=Decimal("10000"), current_value=Decimal("15000"))

    views = [
        _view(pos1, value=Decimal("6000")),
        _view(pos2, value=Decimal("4000")),
        _view(pos3, value=Decimal("3000")),
        _view(pos4, value=Decimal("15000")),
    ]

    allocation = allocation_by_type(views)
    summary = summarize(views)

    # Sum of allocation values should equal summary.total_value
    allocation_sum = sum(val for _, val in allocation)
    assert allocation_sum == summary.total_value


def test_allocation_by_type_unavailable_excluded():
    """Views with unavailable price are excluded from allocation."""
    pos1 = AssetPosition(id="RELIANCE.NS", asset_type=AssetType.STOCK, name="Reliance",
                         invested_amount=Decimal("5000"), quantity=Decimal("10"))
    pos2 = AssetPosition(id="TCS.NS", asset_type=AssetType.STOCK, name="TCS",
                         invested_amount=Decimal("3000"), quantity=Decimal("5"))

    views = [
        _view(pos1, value=Decimal("6000")),
        _view(pos2, value=None, status="unavailable"),
    ]

    allocation = allocation_by_type(views)
    # Only RELIANCE should be in allocation
    assert len(allocation) == 1
    assert allocation[0][0] == AssetType.STOCK
    assert allocation[0][1] == Decimal("6000")


def test_allocation_by_type_stale_included():
    """Stale views are included in allocation."""
    pos1 = AssetPosition(id="RELIANCE.NS", asset_type=AssetType.STOCK, name="Reliance",
                         invested_amount=Decimal("5000"), quantity=Decimal("10"))
    pos2 = AssetPosition(id="TCS.NS", asset_type=AssetType.STOCK, name="TCS",
                         invested_amount=Decimal("3000"), quantity=Decimal("5"))

    views = [
        _view(pos1, value=Decimal("6000"), status="fresh"),
        _view(pos2, value=Decimal("4000"), status="stale"),
    ]

    allocation = allocation_by_type(views)
    # Both should be included
    assert len(allocation) == 1  # Both STOCK, merged
    assert allocation[0][0] == AssetType.STOCK
    assert allocation[0][1] == Decimal("10000")  # 6000 + 4000


def test_allocation_by_type_manual_included():
    """Manual positions (REAL_ESTATE, SAVINGS) with current_value are included."""
    pos1 = AssetPosition(id="RE-001", asset_type=AssetType.REAL_ESTATE, name="Apartment",
                         invested_amount=Decimal("10000"), current_value=Decimal("15000"))
    pos2 = AssetPosition(id="SAV-001", asset_type=AssetType.SAVINGS, name="Emergency",
                         invested_amount=Decimal("5000"), current_value=Decimal("5000"))

    views = [
        _view(pos1, value=Decimal("15000")),
        _view(pos2, value=Decimal("5000")),
    ]

    allocation = allocation_by_type(views)
    assert len(allocation) == 2
    # Should be sorted by value desc
    assert allocation[0][0] == AssetType.REAL_ESTATE
    assert allocation[0][1] == Decimal("15000")
    assert allocation[1][0] == AssetType.SAVINGS
    assert allocation[1][1] == Decimal("5000")


def test_allocation_by_type_sorting():
    """Allocation sorted by value descending."""
    pos1 = AssetPosition(id="RELIANCE.NS", asset_type=AssetType.STOCK, name="Reliance",
                         invested_amount=Decimal("5000"), quantity=Decimal("10"))
    pos2 = AssetPosition(id="BTC-INR", asset_type=AssetType.CRYPTO, name="Bitcoin",
                         invested_amount=Decimal("2000"), quantity=Decimal("0.1"))

    views = [
        _view(pos1, value=Decimal("3000")),
        _view(pos2, value=Decimal("5000")),
    ]

    allocation = allocation_by_type(views)
    # Crypto should be first (higher value)
    assert allocation[0][0] == AssetType.CRYPTO
    assert allocation[0][1] == Decimal("5000")
    assert allocation[1][0] == AssetType.STOCK
    assert allocation[1][1] == Decimal("3000")


def test_allocation_by_type_empty_input():
    """Empty input returns empty list."""
    allocation = allocation_by_type([])
    assert allocation == []


def test_allocation_by_type_zero_values_dropped():
    """Zero values are dropped from allocation."""
    pos1 = AssetPosition(id="RELIANCE.NS", asset_type=AssetType.STOCK, name="Reliance",
                         invested_amount=Decimal("5000"), quantity=Decimal("10"))
    pos2 = AssetPosition(id="TCS.NS", asset_type=AssetType.STOCK, name="TCS",
                         invested_amount=Decimal("3000"), quantity=Decimal("5"))

    views = [
        _view(pos1, value=Decimal("0")),  # zero value
        _view(pos2, value=Decimal("4000")),
    ]

    allocation = allocation_by_type(views)
    assert len(allocation) == 1
    assert allocation[0][0] == AssetType.STOCK
    assert allocation[0][1] == Decimal("4000")


def test_allocation_by_type_returns_decimal():
    """Allocation values are Decimal."""
    pos1 = AssetPosition(id="RELIANCE.NS", asset_type=AssetType.STOCK, name="Reliance",
                         invested_amount=Decimal("5000"), quantity=Decimal("10"))
    views = [_view(pos1, value=Decimal("6000"))]

    allocation = allocation_by_type(views)
    assert isinstance(allocation[0][1], Decimal)


# ---- pnl_by_holding tests


def test_pnl_by_holding_signs():
    """P&L values have correct signs (positive for gain, negative for loss)."""
    pos1 = AssetPosition(id="RELIANCE.NS", asset_type=AssetType.STOCK, name="Reliance",
                         invested_amount=Decimal("5000"), quantity=Decimal("10"))
    pos2 = AssetPosition(id="TCS.NS", asset_type=AssetType.STOCK, name="TCS",
                         invested_amount=Decimal("3000"), quantity=Decimal("5"))

    views = [
        _view(pos1, value=Decimal("6000")),  # gain of 1000
        _view(pos2, value=Decimal("2000")),  # loss of 1000
    ]

    pnl = pnl_by_holding(views)
    assert len(pnl) == 2
    # Sorted by P&L desc
    assert pnl[0][0] == "Reliance"
    assert pnl[0][1] == Decimal("1000")  # gain
    assert pnl[1][0] == "TCS"
    assert pnl[1][1] == Decimal("-1000")  # loss


def test_pnl_by_holding_unavailable_excluded():
    """Views with unavailable price are excluded from P&L."""
    pos1 = AssetPosition(id="RELIANCE.NS", asset_type=AssetType.STOCK, name="Reliance",
                         invested_amount=Decimal("5000"), quantity=Decimal("10"))
    pos2 = AssetPosition(id="TCS.NS", asset_type=AssetType.STOCK, name="TCS",
                         invested_amount=Decimal("3000"), quantity=Decimal("5"))

    views = [
        _view(pos1, value=Decimal("6000")),
        _view(pos2, value=None, status="unavailable"),
    ]

    pnl = pnl_by_holding(views)
    assert len(pnl) == 1
    assert pnl[0][0] == "Reliance"


def test_pnl_by_holding_stale_included():
    """Stale views are included in P&L."""
    pos1 = AssetPosition(id="RELIANCE.NS", asset_type=AssetType.STOCK, name="Reliance",
                         invested_amount=Decimal("5000"), quantity=Decimal("10"))
    pos2 = AssetPosition(id="TCS.NS", asset_type=AssetType.STOCK, name="TCS",
                         invested_amount=Decimal("3000"), quantity=Decimal("5"))

    views = [
        _view(pos1, value=Decimal("6000"), status="fresh"),
        _view(pos2, value=Decimal("2000"), status="stale"),
    ]

    pnl = pnl_by_holding(views)
    assert len(pnl) == 2


def test_pnl_by_holding_empty_input():
    """Empty input returns empty list."""
    pnl = pnl_by_holding([])
    assert pnl == []


def test_pnl_by_holding_returns_decimal():
    """P&L values are Decimal."""
    pos1 = AssetPosition(id="RELIANCE.NS", asset_type=AssetType.STOCK, name="Reliance",
                         invested_amount=Decimal("5000"), quantity=Decimal("10"))
    views = [_view(pos1, value=Decimal("6000"))]

    pnl = pnl_by_holding(views)
    assert isinstance(pnl[0][1], Decimal)


# ---- chart widget tests (via dashboard integration)


def test_dashboard_renders_with_zero_views():
    """Dashboard renders correctly with no views."""
    from src.ui.dashboard import build_dashboard
    control = build_dashboard([])
    assert control is not None


def test_dashboard_renders_with_only_manual_views():
    """Dashboard renders with only manual (REAL_ESTATE, SAVINGS) views."""
    from src.ui.dashboard import build_dashboard

    pos1 = AssetPosition(id="RE-001", asset_type=AssetType.REAL_ESTATE, name="Apartment",
                         invested_amount=Decimal("10000"), current_value=Decimal("15000"))
    pos2 = AssetPosition(id="SAV-001", asset_type=AssetType.SAVINGS, name="Emergency",
                         invested_amount=Decimal("5000"), current_value=Decimal("5000"))

    views = [
        _view(pos1, value=Decimal("15000")),
        _view(pos2, value=Decimal("5000")),
    ]

    control = build_dashboard(views)
    assert control is not None


def test_dashboard_renders_with_demo_mix():
    """Dashboard renders with demo-like mix of STOCK, CRYPTO, REAL_ESTATE, SAVINGS."""
    from src.ui.dashboard import build_dashboard

    pos1 = AssetPosition(id="RELIANCE.NS", asset_type=AssetType.STOCK, name="Reliance",
                         invested_amount=Decimal("5000"), quantity=Decimal("10"))
    pos2 = AssetPosition(id="BTC-INR", asset_type=AssetType.CRYPTO, name="Bitcoin",
                         invested_amount=Decimal("2000"), quantity=Decimal("0.1"))
    pos3 = AssetPosition(id="RE-001", asset_type=AssetType.REAL_ESTATE, name="Apartment",
                         invested_amount=Decimal("10000"), current_value=Decimal("15000"))
    pos4 = AssetPosition(id="SAV-001", asset_type=AssetType.SAVINGS, name="Emergency",
                         invested_amount=Decimal("5000"), current_value=Decimal("5000"))

    views = [
        _view(pos1, value=Decimal("6000")),
        _view(pos2, value=Decimal("3000")),
        _view(pos3, value=Decimal("15000")),
        _view(pos4, value=Decimal("5000")),
    ]

    control = build_dashboard(views)
    assert control is not None


def test_dashboard_mock_demo_labels_shown():
    """Mock/demo labels still shown when flags are set."""
    from src.ui.dashboard import build_dashboard

    pos1 = AssetPosition(id="RELIANCE.NS", asset_type=AssetType.STOCK, name="Reliance",
                         invested_amount=Decimal("5000"), quantity=Decimal("10"))
    views = [_view(pos1, value=Decimal("6000"))]

    # With demo_mode
    control = build_dashboard(views, demo_mode=True)
    text = " ".join(_text_values(control))
    assert "DEMO MODE" in text

    # With mock_mode
    control = build_dashboard(views, mock_mode=True)
    text = " ".join(_text_values(control))
    assert "MOCK PRICES" in text


def _text_values(control):
    """Extract all text values from a control tree."""
    out = []

    def collect(c):
        if hasattr(c, "value") and isinstance(c.value, str):
            out.append(c.value)
        for child in getattr(c, "controls", None) or []:
            collect(child)
        content = getattr(c, "content", None)
        if content is not None and not isinstance(content, str):
            collect(content)

    # Handle SafeArea (has content, not controls)
    if hasattr(control, "content") and control.content is not None:
        collect(control.content)
    # Also handle controls directly
    for c in getattr(control, "controls", []) or []:
        collect(c)
    return out


# ---- donut percentages sum to 100.0 within rounding


def test_allocation_percentages_sum_to_100():
    """Donut percentages sum to 100.0 within rounding."""
    pos1 = AssetPosition(id="RELIANCE.NS", asset_type=AssetType.STOCK, name="Reliance",
                         invested_amount=Decimal("5000"), quantity=Decimal("10"))
    pos2 = AssetPosition(id="TCS.NS", asset_type=AssetType.STOCK, name="TCS",
                         invested_amount=Decimal("3000"), quantity=Decimal("5"))
    pos3 = AssetPosition(id="BTC-INR", asset_type=AssetType.CRYPTO, name="Bitcoin",
                         invested_amount=Decimal("2000"), quantity=Decimal("0.1"))

    views = [
        _view(pos1, value=Decimal("6000")),
        _view(pos2, value=Decimal("3000")),
        _view(pos3, value=Decimal("1000")),
    ]

    allocation = allocation_by_type(views)
    total = sum(val for _, val in allocation)

    # Calculate percentages
    percentages = [(val / total * Decimal(100)).quantize(Decimal("0.1")) for _, val in allocation]
    total_pct = sum(percentages)

    # Should be 100.0 within rounding (allow 0.1 difference due to rounding)
    assert abs(total_pct - Decimal("100.0")) <= Decimal("0.1")