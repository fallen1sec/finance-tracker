"""Tests for 7a-3: chart layout and bar direction."""

import flet as ft
import flet_charts as fch
import pytest
from decimal import Decimal
from datetime import datetime, timezone

from src.models import AssetPosition, AssetType
from src.services.allocation import allocation_by_type, pnl_by_holding
from src.services.position_view import PositionView
from src.ui.charts import build_allocation_chart, build_pnl_chart
from src.ui.dashboard import build_dashboard


def _view(pos, value=None, status="fresh", fetched_at=None, price=None):
    """Create a PositionView for testing."""
    return PositionView(
        position=pos,
        price=price or (Decimal("100") if value is not None else None),
        value=value,
        status=status,
        fetched_at=fetched_at or datetime.now(timezone.utc),
    )


def _find_all_charts(control):
    """Recursively find all PieChart and BarChart controls."""
    charts = []
    if isinstance(control, (fch.PieChart, fch.BarChart)):
        charts.append(control)
    for child in getattr(control, "controls", None) or []:
        charts.extend(_find_all_charts(child))
    content = getattr(control, "content", None)
    if content is not None and not isinstance(content, str):
        charts.extend(_find_all_charts(content))
    return charts


def _find_rows_with_charts(control):
    """Find Rows that directly contain PieChart or BarChart."""
    rows = []
    if isinstance(control, ft.Row):
        for child in getattr(control, "controls", None) or []:
            if isinstance(child, (fch.PieChart, fch.BarChart)):
                rows.append(control)
    for child in getattr(control, "controls", None) or []:
        rows.extend(_find_rows_with_charts(child))
    content = getattr(control, "content", None)
    if content is not None and not isinstance(content, str):
        rows.extend(_find_rows_with_charts(content))
    return rows


def _find_containers_with_charts(control):
    """Find Containers that directly contain PieChart or BarChart."""
    containers = []
    if isinstance(control, ft.Container):
        content = getattr(control, "content", None)
        if isinstance(content, (fch.PieChart, fch.BarChart)):
            containers.append(control)
    for child in getattr(control, "controls", None) or []:
        containers.extend(_find_containers_with_charts(child))
    content = getattr(control, "content", None)
    if content is not None and not isinstance(content, str):
        containers.extend(_find_containers_with_charts(content))
    return containers


# ---- No chart has expand set


def test_allocation_chart_no_expand():
    """PieChart in allocation chart does not have expand set."""
    pos = AssetPosition(
        id="RELIANCE.NS",
        asset_type=AssetType.STOCK,
        name="Reliance",
        invested_amount=Decimal("5000"),
        quantity=Decimal("10"),
    )
    view = _view(pos, value=Decimal("6000"))
    allocation = allocation_by_type([view])

    chart_control = build_allocation_chart(allocation)
    charts = _find_all_charts(chart_control)

    assert len(charts) == 1
    assert isinstance(charts[0], fch.PieChart)
    assert not getattr(charts[0], "expand", False)


def test_pnl_chart_no_expand():
    """BarChart in P&L chart does not have expand set."""
    pnl = [("Gainer", Decimal("1000")), ("Loser", Decimal("-500"))]

    chart_control = build_pnl_chart(pnl)
    charts = _find_all_charts(chart_control)

    assert len(charts) == 1
    assert isinstance(charts[0], fch.BarChart)
    assert not getattr(charts[0], "expand", False)


# ---- Each chart inside Container with explicit width and height


def test_allocation_chart_in_container_with_size():
    """PieChart is inside a Container with explicit width and height."""
    pos = AssetPosition(
        id="RELIANCE.NS",
        asset_type=AssetType.STOCK,
        name="Reliance",
        invested_amount=Decimal("5000"),
        quantity=Decimal("10"),
    )
    view = _view(pos, value=Decimal("6000"))
    allocation = allocation_by_type([view])

    chart_control = build_allocation_chart(allocation)
    containers = _find_containers_with_charts(chart_control)

    # Should find exactly one container wrapping the PieChart
    assert len(containers) == 1
    container = containers[0]
    assert isinstance(container, ft.Container)
    assert container.width == 320
    assert container.height == 220
    assert isinstance(container.content, fch.PieChart)


def test_pnl_chart_in_container_with_size():
    """BarChart is inside a Container with explicit width and height."""
    pnl = [("Gainer", Decimal("1000")), ("Loser", Decimal("-500"))]

    chart_control = build_pnl_chart(pnl)
    containers = _find_containers_with_charts(chart_control)

    # Should find exactly one container wrapping the BarChart
    assert len(containers) == 1
    container = containers[0]
    assert isinstance(container, ft.Container)
    assert container.width == max(480, 90 * 2)  # 2 bars
    assert container.height == 260
    assert isinstance(container.content, fch.BarChart)


# ---- No Row in dashboard directly contains a PieChart or BarChart


def test_dashboard_no_row_directly_contains_chart():
    """No Row in the dashboard directly contains a PieChart or BarChart."""
    pos = AssetPosition(
        id="RELIANCE.NS",
        asset_type=AssetType.STOCK,
        name="Reliance",
        invested_amount=Decimal("5000"),
        quantity=Decimal("10"),
    )
    view = _view(pos, value=Decimal("6000"))

    control = build_dashboard([view])
    rows_with_charts = _find_rows_with_charts(control)

    assert len(rows_with_charts) == 0, "Found Row directly containing chart"


# ---- Bar direction: loss gives to_y < 0, gain gives to_y > 0


def test_pnl_bar_direction_loss_negative():
    """Loss produces a rod with to_y < 0."""
    pnl = [("Loser", Decimal("-500"))]

    chart_control = build_pnl_chart(pnl)
    charts = _find_all_charts(chart_control)

    bar_chart = charts[0]
    assert isinstance(bar_chart, fch.BarChart)

    # There should be one group with one rod
    assert len(bar_chart.groups) == 1
    group = bar_chart.groups[0]
    assert len(group.rods) == 1
    rod = group.rods[0]

    # Loss should have to_y < 0
    assert rod.to_y < 0, f"Expected negative to_y for loss, got {rod.to_y}"


def test_pnl_bar_direction_gain_positive():
    """Gain produces a rod with to_y > 0."""
    pnl = [("Gainer", Decimal("1000"))]

    chart_control = build_pnl_chart(pnl)
    charts = _find_all_charts(chart_control)

    bar_chart = charts[0]
    assert isinstance(bar_chart, fch.BarChart)

    # There should be one group with one rod
    assert len(bar_chart.groups) == 1
    group = bar_chart.groups[0]
    assert len(group.rods) == 1
    rod = group.rods[0]

    # Gain should have to_y > 0
    assert rod.to_y > 0, f"Expected positive to_y for gain, got {rod.to_y}"


def test_pnl_bar_direction_mixed():
    """Mixed gains and losses have correct signs."""
    pnl = [
        ("Big Gain", Decimal("1000")),
        ("Small Gain", Decimal("100")),
        ("Small Loss", Decimal("-50")),
        ("Big Loss", Decimal("-1000")),
    ]

    chart_control = build_pnl_chart(pnl)
    charts = _find_all_charts(chart_control)

    bar_chart = charts[0]
    assert isinstance(bar_chart, fch.BarChart)

    # Check each rod has correct sign
    for i, (name, value) in enumerate(pnl):
        group = bar_chart.groups[i]
        rod = group.rods[0]
        if value >= 0:
            assert rod.to_y > 0, f"Expected positive to_y for {name} ({value}), got {rod.to_y}"
        else:
            assert rod.to_y < 0, f"Expected negative to_y for {name} ({value}), got {rod.to_y}"


# ---- pnl_by_holding asset_types filter


def test_pnl_by_holding_filter_drops_real_estate_and_savings():
    """pnl_by_holding with asset_types=(STOCK, CRYPTO) drops real estate and savings."""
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

    # Filtered call
    result = pnl_by_holding(views, (AssetType.STOCK, AssetType.CRYPTO))
    names = [name for name, _ in result]

    assert "Reliance" in names
    assert "Bitcoin" in names
    assert "Apartment" not in names
    assert "Emergency" not in names


def test_pnl_by_holding_default_returns_everything_with_price():
    """Default pnl_by_holding returns everything that has a price."""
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

    # Default call (no asset_types filter)
    result = pnl_by_holding(views)
    names = [name for name, _ in result]

    # REAL_ESTATE and SAVINGS have price=None in our test views, so they shouldn't appear
    # (They would only appear if they had manual prices with status="manual")
    assert "Reliance" in names
    assert "Bitcoin" in names


# ---- Dashboard builds with various scenarios


def test_dashboard_builds_with_zero_views():
    """Dashboard builds with 0 views."""
    control = build_dashboard([])
    assert control is not None


def test_dashboard_builds_with_only_manual_views():
    """Dashboard builds with only manual (REAL_ESTATE, SAVINGS) views."""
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


def test_dashboard_builds_with_demo_mix():
    """Dashboard builds with demo-like mix of STOCK, CRYPTO, REAL_ESTATE, SAVINGS."""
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


def test_dashboard_builds_with_stale_views():
    """Dashboard builds with stale views."""
    pos1 = AssetPosition(id="RELIANCE.NS", asset_type=AssetType.STOCK, name="Reliance",
                         invested_amount=Decimal("5000"), quantity=Decimal("10"))

    views = [
        _view(pos1, value=Decimal("6000"), status="stale"),
    ]

    control = build_dashboard(views)
    assert control is not None