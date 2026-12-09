"""Flet dashboard UI for the Finance Tracker.

Builds the cross-platform visual layout: header, stat cards and asset
positions list. ``build_growth_chart`` is kept for a future real-holdings
chart but is not rendered by ``build_dashboard``.
"""

import flet as ft
import flet_charts as fch

from decimal import Decimal
from dataclasses import replace

from src.models import AssetPosition, AssetType
from src.services.allocation import allocation_by_type, pnl_by_holding
from src.services.summary import summarize
from src.services.position_view import PositionView
from src.ui.chart_adapter import axis_position_to_float, to_chart_float
from src.ui.charts import (
    build_allocation_chart,
    build_no_priced_holdings_placeholder,
    build_pnl_chart,
)
from src.ui.formatting import (
    add_holding_button_label,
    allocation_chart_title,
    delete_button_tooltip,
    edit_button_tooltip,
    excluded_holdings_note,
    holdings_without_price_note,
    mock_prices_label,
    no_priced_holdings_text,
    pnl_chart_title,
    pnl_percentage_label,
    stale_totals_note,
)


SAMPLE_POSITIONS: list[AssetPosition] = [
    AssetPosition(
        id="nippon-lc",
        asset_type=AssetType.STOCK,
        name="Nippon Large Cap Fund",
        invested_amount=Decimal("90000.00"),
        current_value=Decimal("113667.29"),
    ),
    AssetPosition(
        id="btc-001",
        asset_type=AssetType.CRYPTO,
        name="Bitcoin",
        invested_amount=Decimal("50000.00"),
        current_value=Decimal("62000.00"),
    ),
    AssetPosition(
        id="re-001",
        asset_type=AssetType.REAL_ESTATE,
        name="Apartment (Mumbai)",
        invested_amount=Decimal("50000.00"),
        current_value=Decimal("75000.00"),
    ),
    AssetPosition(
        id="sav-001",
        asset_type=AssetType.SAVINGS,
        name="Emergency Fund",
        invested_amount=Decimal("30000.00"),
        current_value=Decimal("30000.00"),
    ),
]


def _currency(value: Decimal) -> str:
    return f"₹{value:,.2f}"


def _short_currency(value: Decimal) -> str:
    if value >= Decimal("1000000"):
        return f"₹{value / 1000000:.2f}M"
    if value >= Decimal("1000"):
        return f"₹{value / 1000:.2f}K"
    return f"₹{value:.0f}"


def _stat_card(title: str, value: str, subtitle: str) -> ft.Container:
    return ft.Container(
        padding=16,
        bgcolor=ft.Colors.with_opacity(0.08, ft.Colors.BLUE_GREY),
        border=ft.Border.all(1, ft.Colors.with_opacity(0.25, ft.Colors.BLUE_GREY)),
        border_radius=12,
        content=ft.Column(
            spacing=4,
            controls=[
                ft.Text(
                    title,
                    size=13,
                    color=ft.Colors.with_opacity(0.7, ft.Colors.ON_SURFACE),
                ),
                ft.Text(
                    value,
                    size=22,
                    weight=ft.FontWeight.BOLD,
                    color=ft.Colors.ON_SURFACE,
                ),
                ft.Text(
                    subtitle,
                    size=12,
                    color=ft.Colors.with_opacity(0.6, ft.Colors.ON_SURFACE),
                ),
            ],
        ),
    )


def build_growth_chart(snapshots: list[dict]) -> fch.LineChart:
    """Build a Fl_chart line chart from monthly balance snapshots."""
    balances = [to_chart_float(s["balance"]) for s in snapshots]
    max_y = max(balances, default=0.0) * 1.15
    if max_y <= 0:
        max_y = 1.0
    top = max_y / 4.0
    left_labels = [
        fch.ChartAxisLabel(
            value=round(max_y * i / 4, 2),
            label=ft.Text(
                _short_currency(Decimal(str(max_y * i / 4))),
                size=14,
                weight=ft.FontWeight.BOLD,
            ),
        )
        for i in range(5)
    ]
    bottom_labels = [
        fch.ChartAxisLabel(
            value=axis_position_to_float(m),
            label=ft.Container(
                margin=ft.Margin(top=10),
                content=ft.Text(
                    value=f"{m}M",
                    size=16,
                    weight=ft.FontWeight.BOLD,
                    color=ft.Colors.with_opacity(0.5, ft.Colors.ON_SURFACE),
                ),
            ),
        )
        for m in (0, 12, 24, 36)
    ]
    return fch.LineChart(
        data_series=[
            fch.LineChartData(
                stroke_width=4,
                color=ft.Colors.TEAL,
                curved=True,
                rounded_stroke_cap=True,
                points=[fch.LineChartDataPoint(s["month"], to_chart_float(s["balance"])) for s in snapshots],
            )
        ],
        min_y=0,
        max_y=max_y,
        min_x=0,
        max_x=max(s["month"] for s in snapshots),
        expand=True,
        border=ft.Border(
            bottom=ft.BorderSide(4, ft.Colors.with_opacity(0.5, ft.Colors.ON_SURFACE))
        ),
        tooltip=fch.LineChartTooltip(
            bgcolor=ft.Colors.with_opacity(0.8, ft.Colors.BLUE_GREY)
        ),
        horizontal_grid_lines=fch.ChartGridLines(
            interval=top,
            color=ft.Colors.with_opacity(0.2, ft.Colors.ON_SURFACE),
            width=1,
        ),
        vertical_grid_lines=fch.ChartGridLines(
            interval=12,
            color=ft.Colors.with_opacity(0.2, ft.Colors.ON_SURFACE),
            width=1,
        ),
        left_axis=fch.ChartAxis(label_size=36, labels=left_labels),
        bottom_axis=fch.ChartAxis(label_size=32, labels=bottom_labels),
    )


def _format_as_of(fetched_at) -> str:
    """Format fetched_at as 'as of HH:MM' in local time."""
    if fetched_at is None:
        return ""
    local_time = fetched_at.astimezone()
    return f"as of {local_time.strftime('%H:%M')}"


def _position_row(
    view,
    on_edit_holding=None,
    on_delete_holding=None,
) -> ft.Control:
    """Build a row for a single position view."""
    pos = view.position
    pnl = view.value - pos.invested_amount if view.value is not None else pos.total_return
    pnl_color = ft.Colors.GREEN if pnl >= 0 else ft.Colors.RED

    # Determine what to show for current value
    if view.value is not None:
        current_value_display = f"₹{view.value:,.2f}"
        as_of_text = _format_as_of(view.fetched_at)
        if view.status == "stale":
            status_text = f"Stale: refresh failed, showing price from {view.fetched_at.astimezone().strftime('%H:%M')}"
        else:
            status_text = ""
    else:
        current_value_display = "Price unavailable"
        status_text = "Price unavailable"

    # Build status indicator row if needed
    status_controls = []
    if view.fetched_at is not None:
        status_controls.append(
            ft.Text(f"as of {view.fetched_at.astimezone().strftime('%H:%M')}", size=11, color=ft.Colors.with_opacity(0.5, ft.Colors.ON_SURFACE))
        )
    if view.status == "stale":
        status_controls.append(
            ft.Text(f"Stale: refresh failed, showing price from {view.fetched_at.astimezone().strftime('%H:%M')}", size=11, color=ft.Colors.AMBER)
        )
    elif view.status == "unavailable":
        status_controls.append(
            ft.Text("Price unavailable", size=11, color=ft.Colors.RED)
        )

    # Edit/Delete buttons only for STOCK and CRYPTO when callbacks are given
    action_buttons = []
    if pos.asset_type in (AssetType.STOCK, AssetType.CRYPTO):
        if on_edit_holding is not None:
            action_buttons.append(
                ft.IconButton(
                    icon=ft.Icons.EDIT,
                    tooltip=edit_button_tooltip(),
                    on_click=lambda _e, p=pos: on_edit_holding(p),
                )
            )
        if on_delete_holding is not None:
            action_buttons.append(
                ft.IconButton(
                    icon=ft.Icons.DELETE,
                    tooltip=delete_button_tooltip(),
                    on_click=lambda _e, p=pos: on_delete_holding(p),
                )
            )

    # Asset type text + buttons grouped in an inner Row on the right
    right_controls = [
        ft.Text(
            pos.asset_type.value.replace("_", " ").title(),
            size=12,
            color=ft.Colors.with_opacity(0.7, ft.Colors.ON_SURFACE),
        ),
    ]
    right_controls.extend(action_buttons)

    header_controls = [
        ft.Text(
            pos.name,
            size=14,
            weight=ft.FontWeight.BOLD,
            color=ft.Colors.ON_SURFACE,
        ),
        ft.Row(
            spacing=4,
            tight=True,
            controls=right_controls,
        ),
    ]

    return ft.Container(
        padding=12,
        bgcolor=ft.Colors.with_opacity(0.05, ft.Colors.BLUE_GREY),
        border=ft.Border.all(1, ft.Colors.with_opacity(0.2, ft.Colors.BLUE_GREY)),
        border_radius=8,
        content=ft.Column(
            spacing=6,
            controls=[
                ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    spacing=8,
                    controls=header_controls,
                ),
                ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    controls=[
                        ft.Text(
                            "Invested",
                            size=12,
                            color=ft.Colors.with_opacity(0.6, ft.Colors.ON_SURFACE),
                        ),
                        ft.Text(
                            f"₹{pos.invested_amount:,.2f}",
                            size=12,
                            color=ft.Colors.ON_SURFACE,
                        ),
                    ],
                ),
                ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    controls=[
                        ft.Text(
                            "Current Value",
                            size=12,
                            color=ft.Colors.with_opacity(0.6, ft.Colors.ON_SURFACE),
                        ),
                        ft.Text(
                            f"₹{view.value:,.2f}" if view.value is not None else "Price unavailable",
                            size=12,
                            color=ft.Colors.ON_SURFACE,
                        ),
                    ],
                ),
                ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    controls=[
                        ft.Text(
                            "P&L",
                            size=12,
                            color=ft.Colors.with_opacity(0.6, ft.Colors.ON_SURFACE),
                        ),
                        ft.Text(
                            f"₹{view.value - pos.invested_amount:,.2f}" if view.value is not None else "N/A",
                            size=12,
                            weight=ft.FontWeight.BOLD,
                            color=pnl_color,
                        ),
                    ],
                ),
                *(
                    [ft.Row(
                        alignment=ft.MainAxisAlignment.START,
                        controls=status_controls,
                    )] if status_controls else []
                ),
            ],
        ),
    )


def build_positions_list(
    views: list,
    on_edit_holding=None,
    on_delete_holding=None,
) -> ft.Control:
    if not views:
        return ft.Text(
            "No holdings yet",
            size=16,
            color=ft.Colors.with_opacity(0.6, ft.Colors.ON_SURFACE),
        )
    return ft.Column(
        spacing=8,
        controls=[
            _position_row(v, on_edit_holding=on_edit_holding, on_delete_holding=on_delete_holding)
            for v in views
        ],
    )


def build_dashboard(
    views: list | None = None,
    demo_mode: bool = False,
    mock_mode: bool = False,
    on_add_holding=None,
    on_edit_holding=None,
    on_delete_holding=None,
) -> ft.Control:
    """Build the dashboard from PositionView objects.

    Args:
        views: List of PositionView objects with price and freshness info.
        demo_mode: When True, shows a visible "DEMO MODE" label in the header.
        mock_mode: When True, shows a visible "MOCK PRICES (not real)" label.
        on_add_holding: When given, an "Add holding" button appears in the
            header row; when None, nothing extra is shown.
        on_edit_holding: When given, an edit button appears on stock/crypto rows.
        on_delete_holding: When given, a delete button appears on stock/crypto rows.
    """
    views = views if views is not None else []

    summary = summarize(views)

    # Chart inputs are computed once so the empty charts card can show its
    # message a single time instead of once per chart.
    allocation = allocation_by_type(views)
    pnl = pnl_by_holding(views, (AssetType.STOCK, AssetType.CRYPTO))

    # P&L subtitle: percentage hidden when nothing is invested; notes live in ui/
    pnl_text = pnl_percentage_label(summary.pnl_percentage)
    note_texts: list[str] = []
    if summary.excluded_count > 0:
        note_texts.append(excluded_holdings_note(summary.excluded_count))
    if summary.includes_stale:
        note_texts.append(stale_totals_note())
    subtitle = " · ".join(part for part in (pnl_text, *note_texts) if part)

    stats = [
        _stat_card(
            "Portfolio Invested",
            f"₹{summary.total_invested:,.2f}",
            f"{len(views)} asset positions",
        ),
        _stat_card(
            "Portfolio Value",
            f"₹{summary.total_value:,.2f}",
            f"{len(views)} asset positions",
        ),
        _stat_card(
            "Total P&L",
            f"₹{summary.total_pnl:,.2f}",
            subtitle,
        ),
    ]

    return ft.SafeArea(
        expand=True,
        content=ft.Container(
            padding=ft.Padding(
                top=16, left=20, right=20, bottom=16
            ),
            content=ft.Column(
                expand=True,
                scroll=ft.ScrollMode.AUTO,
                spacing=16,
                # Stretch so the cards fill the available width whether or not
                # there is data inside them.
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                controls=[
                    ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        controls=[
                            ft.Column(
                                spacing=2,
                                controls=[
                                    ft.Text(
                                        "Finance Tracker",
                                        size=24,
                                        weight=ft.FontWeight.BOLD,
                                        color=ft.Colors.ON_SURFACE,
                                    ),
                                    ft.Text(
                                        "All-in-one personal finance",
                                        size=13,
                                        color=ft.Colors.with_opacity(0.6, ft.Colors.ON_SURFACE),
                                    ),
                                ],
                            ),
                            *(
                                [
                                    ft.Container(
                                        padding=4,
                                        content=ft.Text(
                                            "DEMO MODE",
                                            size=12,
                                            weight=ft.FontWeight.BOLD,
                                            color=ft.Colors.ON_SURFACE,
                                            bgcolor=ft.Colors.with_opacity(
                                                0.2, ft.Colors.AMBER
                                            ),
                                        ),
                                    )
                                ]
                                if demo_mode
                                else []
                            ),
                            *(
                                [
                                    ft.Container(
                                        padding=4,
                                        content=ft.Text(
                                            mock_prices_label(),
                                            size=12,
                                            weight=ft.FontWeight.BOLD,
                                            color=ft.Colors.ON_SURFACE,
                                            bgcolor=ft.Colors.with_opacity(
                                                0.2, ft.Colors.AMBER
                                            ),
                                        ),
                                    )
                                ]
                                if mock_mode
                                else []
                            ),
                            *(
                                [
                                    ft.Button(
                                        add_holding_button_label(),
                                        on_click=lambda _e: on_add_holding(),
                                    )
                                ]
                                if on_add_holding is not None
                                else []
                            ),
                            ft.Icon(
                                ft.Icons.SPA,
                                size=40,
                                color=ft.Colors.with_opacity(0.4, ft.Colors.TEAL),
                            ),
                        ],
                    ),
                    ft.ResponsiveRow(
                        spacing=12,
                        run_spacing=12,
                        controls=stats,
                    ),
                    # Allocation and P&L charts
                    ft.Container(
                        padding=16,
                        bgcolor=ft.Colors.with_opacity(0.05, ft.Colors.BLUE_GREY),
                        border=ft.Border.all(1, ft.Colors.with_opacity(0.2, ft.Colors.BLUE_GREY)),
                        border_radius=12,
                        content=ft.Column(
                            spacing=16,
                            controls=[
                                *(
                                    [build_allocation_chart(allocation), build_pnl_chart(pnl)]
                                    if allocation or pnl
                                    # Nothing to chart at all: one message, not one per chart.
                                    else [build_no_priced_holdings_placeholder()]
                                ),
                                *(
                                    [
                                        ft.Text(
                                            holdings_without_price_note(summary.excluded_count),
                                            size=12,
                                            color=ft.Colors.with_opacity(0.6, ft.Colors.ON_SURFACE),
                                        )
                                    ]
                                    if summary.excluded_count > 0
                                    else []
                                ),
                            ],
                        ),
                    ),
                    ft.Container(
                        padding=16,
                        bgcolor=ft.Colors.with_opacity(0.05, ft.Colors.BLUE_GREY),
                        border=ft.Border.all(1, ft.Colors.with_opacity(0.2, ft.Colors.BLUE_GREY)),
                        border_radius=12,
                        content=ft.Column(
                            spacing=8,
                            controls=[
                                ft.Text(
                                    "Tracked Assets",
                                    size=16,
                                    weight=ft.FontWeight.BOLD,
                                    color=ft.Colors.ON_SURFACE,
                                ),
                                build_positions_list(
                                    views,
                                    on_edit_holding=on_edit_holding,
                                    on_delete_holding=on_delete_holding,
                                ),
                            ],
                        ),
                    ),
                ],
            ),
        ),
    )