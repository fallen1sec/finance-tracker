"""Tests for 7b: tidy charts card layout."""

import flet as ft
import flet_charts as fch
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


def _find_donut_rows(control):
    """Find Rows that directly contain a Container wrapping a PieChart."""
    rows = []
    if isinstance(control, ft.Row):
        for child in getattr(control, "controls", None) or []:
            if isinstance(child, ft.Container) and isinstance(child.content, fch.PieChart):
                rows.append(control)
    for child in getattr(control, "controls", None) or []:
        rows.extend(_find_donut_rows(child))
    content = getattr(control, "content", None)
    if content is not None and not isinstance(content, str):
        rows.extend(_find_donut_rows(content))
    return rows


def _find_scrollable_pnl_rows(control):
    """Find Rows with scroll set that contain a Container wrapping a BarChart."""
    rows = []
    if isinstance(control, ft.Row) and control.scroll is not None:
        for child in getattr(control, "controls", None) or []:
            if isinstance(child, ft.Container) and isinstance(child.content, fch.BarChart):
                rows.append(control)
    for child in getattr(control, "controls", None) or []:
        rows.extend(_find_scrollable_pnl_rows(child))
    content = getattr(control, "content", None)
    if content is not None and not isinstance(content, str):
        rows.extend(_find_scrollable_pnl_rows(content))
    return rows


# ---- Donut Row has exactly two children


def test_donut_row_has_exactly_two_children():
    """The donut Row has exactly two children: donut container and legend column."""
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
    donut_rows = _find_donut_rows(chart_control)

    assert len(donut_rows) == 1, "Expected exactly one donut Row"
    donut_row = donut_rows[0]

    # Exactly two children
    assert len(donut_row.controls) == 2, f"Expected 2 children, got {len(donut_row.controls)}"

    # First child: Container wrapping PieChart (the donut)
    donut_container = donut_row.controls[0]
    assert isinstance(donut_container, ft.Container)
    assert isinstance(donut_container.content, fch.PieChart)
    assert donut_container.width == 320
    assert donut_container.height == 220

    # Second child: Column (the legend)
    legend_column = donut_row.controls[1]
    assert isinstance(legend_column, ft.Column)
    assert len(legend_column.controls) >= 1  # at least one legend entry


def test_donut_row_vertically_centred():
    """The donut Row is vertically centred."""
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
    donut_rows = _find_donut_rows(chart_control)

    assert len(donut_rows) == 1
    donut_row = donut_rows[0]
    assert donut_row.vertical_alignment == ft.CrossAxisAlignment.CENTER


def test_donut_row_contains_no_other_chart():
    """The donut Row contains no chart other than the PieChart."""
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
    donut_rows = _find_donut_rows(chart_control)

    assert len(donut_rows) == 1
    donut_row = donut_rows[0]

    # Count charts in the row - should only be the one PieChart inside the Container
    charts_in_row = []
    for child in donut_row.controls:
        if isinstance(child, (fch.PieChart, fch.BarChart)):
            charts_in_row.append(child)
        if isinstance(child, ft.Container):
            if isinstance(child.content, (fch.PieChart, fch.BarChart)):
                charts_in_row.append(child.content)
    assert len(charts_in_row) == 1
    assert isinstance(charts_in_row[0], fch.PieChart)


# ---- P&L chart inside scrollable Row


def test_pnl_chart_in_scrollable_row():
    """The P&L chart is inside a scrollable Row."""
    pnl = [("Gainer", Decimal("1000")), ("Loser", Decimal("-500"))]

    chart_control = build_pnl_chart(pnl)
    scrollable_rows = _find_scrollable_pnl_rows(chart_control)

    assert len(scrollable_rows) == 1, "Expected exactly one scrollable P&L Row"
    scrollable_row = scrollable_rows[0]
    assert scrollable_row.scroll == ft.ScrollMode.AUTO


def test_pnl_chart_bottom_labels_contain_name_and_amount():
    """Each bottom axis label contains the holding name and its rupee amount."""
    pnl = [
        ("Gainer", Decimal("123456")),    # gain
        ("Loser", Decimal("-7890")),      # loss
        ("Zero", Decimal("0")),           # zero
    ]

    chart_control = build_pnl_chart(pnl)

    # Find the BarChart and check its bottom axis labels
    bar_charts = _find_all_charts(chart_control)
    assert len(bar_charts) == 1
    bar_chart = bar_charts[0]
    assert isinstance(bar_chart, fch.BarChart)

    # Bottom axis should exist
    assert bar_chart.bottom_axis is not None
    labels = bar_chart.bottom_axis.labels
    assert len(labels) == 3

    for i, (name, value) in enumerate(pnl):
        label = labels[i]
        # The label's content is a Container wrapping a Column with two Text elements
        container = label.label
        assert isinstance(container, ft.Container)
        column = container.content
        assert isinstance(column, ft.Column)
        assert len(column.controls) == 2
        # First text is the name
        name_text = column.controls[0]
        assert isinstance(name_text, ft.Text)
        assert name_text.value == name
        # Second text is the rupee amount
        amount_text = column.controls[1]
        assert isinstance(amount_text, ft.Text)
        expected_amount = f"₹{value:,.0f}"
        assert amount_text.value == expected_amount, f"Expected '{expected_amount}', got '{amount_text.value}'"
        assert amount_text.weight == ft.FontWeight.BOLD


# ---- Legend keeps text (name + percentage)


def test_legend_contains_name_and_percentage():
    """Legend rows contain text with name and percentage."""
    pos1 = AssetPosition(
        id="RELIANCE.NS",
        asset_type=AssetType.STOCK,
        name="Reliance",
        invested_amount=Decimal("5000"),
        quantity=Decimal("10"),
    )
    pos2 = AssetPosition(
        id="BTC-INR",
        asset_type=AssetType.CRYPTO,
        name="Bitcoin",
        invested_amount=Decimal("2000"),
        quantity=Decimal("0.1"),
    )
    views = [
        _view(pos1, value=Decimal("6000")),
        _view(pos2, value=Decimal("4000")),
    ]
    allocation = allocation_by_type(views)

    chart_control = build_allocation_chart(allocation)
    donut_rows = _find_donut_rows(chart_control)

    assert len(donut_rows) == 1
    legend_column = donut_rows[0].controls[1]
    assert isinstance(legend_column, ft.Column)

    # Collect all text values from legend
    texts = []

    def collect_texts(c):
        if isinstance(c, ft.Text):
            texts.append(c.value or "")
        for child in getattr(c, "controls", None) or []:
            collect_texts(child)
        content = getattr(c, "content", None)
        if content is not None and not isinstance(content, str):
            collect_texts(content)

    for legend_row in legend_column.controls:
        collect_texts(legend_row)

    # Should contain "Stock" and a percentage
    joined = " ".join(texts)
    assert "Stock" in joined
    assert "%" in joined
    assert "Crypto" in joined


# ---- Dashboard still builds in all cases from 7a-3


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