"""Chart widgets for the Finance Tracker dashboard.

Uses flet-charts to render allocation donut and P&L bar chart.
All float conversions go through chart_adapter.to_chart_float.
"""

import flet as ft
import flet_charts as fch

from decimal import Decimal
from typing import List, Tuple, Optional

from src.models import AssetType
from src.ui.chart_adapter import to_chart_float
from src.ui.formatting import (
    allocation_chart_title,
    pnl_chart_title,
    no_priced_holdings_text,
    asset_type_display_name,
)


# Colors for asset types (consistent palette)
_ASSET_COLORS = {
    AssetType.STOCK: ft.Colors.BLUE_400,
    AssetType.CRYPTO: ft.Colors.PURPLE_400,
    AssetType.REAL_ESTATE: ft.Colors.AMBER_400,
    AssetType.SAVINGS: ft.Colors.GREEN_400,
}


def build_no_priced_holdings_placeholder() -> ft.Control:
    """Build the message shown when there is nothing to chart.

    Wording comes from formatting.no_priced_holdings_text.
    """
    return ft.Text(
        no_priced_holdings_text(),
        size=14,
        color=ft.Colors.with_opacity(0.6, ft.Colors.ON_SURFACE),
    )


def build_allocation_chart(
    allocation: List[Tuple[AssetType, Decimal]],
) -> ft.Control:
    """Build an allocation donut chart with a text legend.

    ``allocation`` is a list of (AssetType, value) tuples already sorted by value desc.
    If empty, returns a text saying no priced holdings to chart.
    """
    if not allocation:
        return build_no_priced_holdings_placeholder()

    total = sum(val for _, val in allocation)
    if total == 0:
        return build_no_priced_holdings_placeholder()

    # Build PieChartSections - no title since legend shows names and percentages
    sections = []
    for asset_type, value in allocation:
        percentage = (value / total * Decimal(100)).quantize(Decimal("0.1"))
        sections.append(
            fch.PieChartSection(
                value=to_chart_float(value),
                color=_ASSET_COLORS.get(asset_type, ft.Colors.GREY_400),
                title="",
                radius=60,
            )
        )

    chart = fch.PieChart(
        sections=sections,
        center_space_radius=50,
        sections_space=1,
        start_degree_offset=-90,
    )

    # Build legend - left-aligned in a Column
    legend_items = []
    for asset_type, value in allocation:
        percentage = (value / total * Decimal(100)).quantize(Decimal("0.1"))
        color = _ASSET_COLORS.get(asset_type, ft.Colors.GREY_400)
        legend_items.append(
            ft.Row(
                spacing=8,
                tight=True,
                controls=[
                    ft.Container(width=12, height=12, bgcolor=color, border_radius=6),
                    ft.Text(f"{asset_type_display_name(asset_type)} {percentage}%", size=12),
                ],
            )
        )

    # Chart in a container with explicit size
    chart_container = ft.Container(
        width=320,
        height=220,
        content=chart,
    )

    legend_column = ft.Column(spacing=4, controls=legend_items)

    # Donut and legend side by side in a Row
    donut_row = ft.Row(
        alignment=ft.MainAxisAlignment.START,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
        controls=[
            chart_container,
            legend_column,
        ],
    )

    return ft.Column(
        spacing=12,
        horizontal_alignment=ft.CrossAxisAlignment.START,
        controls=[
            ft.Text(allocation_chart_title(), size=16, weight=ft.FontWeight.BOLD),
            donut_row,
        ],
    )


def build_pnl_chart(
    pnl: List[Tuple[str, Decimal]],
) -> ft.Control:
    """Build a P&L bar chart.

    ``pnl`` is a list of (name, pnl_value) tuples already sorted by P&L desc.
    Green for gain, red for loss. Rupee amount shown on bottom axis label and tooltip.
    If empty, returns a text saying no priced holdings to chart.
    """
    if not pnl:
        return ft.Text(no_priced_holdings_text(), size=14, color=ft.Colors.with_opacity(0.6, ft.Colors.ON_SURFACE))

    # Build BarChartGroups - to_y is SIGNED value
    groups = []
    for i, (name, value) in enumerate(pnl):
        is_gain = value >= 0
        rod_color = ft.Colors.GREEN_400 if is_gain else ft.Colors.RED_400
        # to_y is the SIGNED value so losses go below zero
        groups.append(
            fch.BarChartGroup(
                x=i,
                rods=[
                    fch.BarChartRod(
                        from_y=0,
                        to_y=to_chart_float(value),
                        width=24,
                        color=rod_color,
                        border_radius=ft.BorderRadius(top_left=4, top_right=4, bottom_left=4, bottom_right=4),
                        tooltip=f"₹{value:,.2f}",
                    )
                ],
            )
        )

    # Determine Y axis range
    max_abs = max(abs(v) for _, v in pnl)
    # Add some padding
    padding = max_abs * Decimal("0.15") if max_abs > 0 else Decimal("1000")
    max_y = to_chart_float(max_abs + padding)
    min_y = to_chart_float(-(max_abs + padding))

    # Bottom axis labels (holding names and amounts)
    bottom_axis = fch.ChartAxis(
        labels=[
            fch.ChartAxisLabel(
                value=i,
                label=ft.Container(
                    padding=ft.Padding(top=4, left=0, right=0, bottom=0),
                    content=ft.Column(
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        spacing=0,
                        controls=[
                            ft.Text(name, size=10, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS, width=80, text_align=ft.TextAlign.CENTER),
                            ft.Text(f"₹{value:,.0f}", size=10, weight=ft.FontWeight.BOLD, text_align=ft.TextAlign.CENTER),
                        ],
                    ),
                ),
            )
            for i, (name, value) in enumerate(pnl)
        ],
        label_size=60,
    )

    # Left axis (values in rupees)
    left_axis = fch.ChartAxis(
        labels=[
            fch.ChartAxisLabel(
                value=0,
                label=ft.Text("₹0", size=10),
            ),
            fch.ChartAxisLabel(
                value=to_chart_float(max_abs),
                label=ft.Text(f"₹{max_abs:,.0f}", size=10),
            ),
            fch.ChartAxisLabel(
                value=to_chart_float(-max_abs),
                label=ft.Text(f"₹{-max_abs:,.0f}", size=10),
            ),
        ],
        label_size=60,
    )

    chart = fch.BarChart(
        groups=groups,
        group_spacing=16,
        baseline_y=0,
        min_y=min_y,
        max_y=max_y,
        bottom_axis=bottom_axis,
        left_axis=left_axis,
        horizontal_grid_lines=fch.ChartGridLines(
            color=ft.Colors.with_opacity(0.1, ft.Colors.ON_SURFACE),
            width=1,
            dash_pattern=[4, 4],
        ),
        interactive=True,
    )

    # Calculate explicit width: max(480, 90 * number_of_bars)
    chart_width = max(480, 90 * len(pnl))
    chart_container = ft.Container(
        width=chart_width,
        height=260,
        content=chart,
    )

    # Wrap in a scrollable Row if chart is wider than typical card
    scrollable_chart = ft.Row(
        controls=[chart_container],
        scroll=ft.ScrollMode.AUTO,
    )

    return ft.Column(
        spacing=12,
        horizontal_alignment=ft.CrossAxisAlignment.START,
        controls=[
            ft.Text(pnl_chart_title(), size=16, weight=ft.FontWeight.BOLD),
            scrollable_chart,
        ],
    )