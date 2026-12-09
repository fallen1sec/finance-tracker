"""Tests for 7c: fix empty-state layout.

Covers the two things 7c changed in src/ui/dashboard.py:

* the charts card shows no_priced_holdings_text() exactly once when there is
  nothing to chart (instead of once per chart builder);
* the dashboard's page Column stretches its cross axis, so the charts card and
  the Tracked Assets card take the available width in the empty state exactly
  as they do with data.
"""

import flet as ft
import flet_charts as fch

from datetime import datetime, timezone
from decimal import Decimal

from src.models import AssetPosition, AssetType
from src.services.position_view import PositionView
from src.ui.dashboard import build_dashboard
from src.ui.formatting import no_priced_holdings_text


def _view(pos, value=None, status="fresh", price=None):
    """Create a PositionView for testing."""
    return PositionView(
        position=pos,
        price=price or (Decimal("100") if value is not None else None),
        value=value,
        status=status,
        fetched_at=datetime.now(timezone.utc),
    )


def _stock_view(id_="RELIANCE.NS", name="Reliance", value="6000"):
    pos = AssetPosition(
        id=id_,
        asset_type=AssetType.STOCK,
        name=name,
        invested_amount=Decimal("5000"),
        quantity=Decimal("10"),
    )
    return _view(pos, value=Decimal(value))


def _manual_view(id_="RE-001", asset_type=AssetType.REAL_ESTATE, name="Apartment", value="15000"):
    pos = AssetPosition(
        id=id_,
        asset_type=asset_type,
        name=name,
        invested_amount=Decimal("10000"),
        current_value=Decimal(value),
    )
    return _view(pos, value=Decimal(value))


def _walk(control):
    """Yield every control in the tree."""
    yield control
    for child in getattr(control, "controls", None) or []:
        yield from _walk(child)
    content = getattr(control, "content", None)
    if content is not None and not isinstance(content, str):
        yield from _walk(content)


def _text_values(control):
    """Every ft.Text value in the tree."""
    return [c.value or "" for c in _walk(control) if isinstance(c, ft.Text)]


def _page_column(control):
    """The scrollable page Column inside SafeArea > Container."""
    for node in _walk(control):
        if isinstance(node, ft.Column) and node.expand and node.scroll is not None:
            return node
    raise AssertionError("dashboard page Column not found")


def _card_containers(page_column):
    """Direct Container children of the page Column (the cards)."""
    return [child for child in page_column.controls if isinstance(child, ft.Container)]


def _card_containing(page_column, predicate):
    """The first card Container whose subtree satisfies predicate."""
    for card in _card_containers(page_column):
        if predicate(card):
            return card
    raise AssertionError("card not found")


def _charts_card(page_column):
    return _card_containing(
        page_column,
        lambda card: any(isinstance(c, (fch.PieChart, fch.BarChart)) for c in _walk(card))
        or no_priced_holdings_text() in _text_values(card),
    )


def _assets_card(page_column):
    return _card_containing(
        page_column,
        lambda card: "Tracked Assets" in _text_values(card),
    )


def _count_message(control):
    return _text_values(control).count(no_priced_holdings_text())


# ---- 1. the empty-state message appears exactly once


def test_zero_views_shows_empty_state_message_exactly_once():
    """With no views at all, the charts card says it once, not once per chart."""
    control = build_dashboard([])
    assert _count_message(control) == 1


def test_charts_card_holds_single_message_when_empty():
    """The charts card's own content is just the one message when nothing is chartable."""
    page_column = _page_column(build_dashboard([]))
    card = _charts_card(page_column)
    inner = card.content
    assert isinstance(inner, ft.Column)
    assert len(inner.controls) == 1
    message = inner.controls[0]
    assert isinstance(message, ft.Text)
    assert message.value == no_priced_holdings_text()


def test_manual_only_views_shows_empty_state_message_exactly_once():
    """Priced manual holdings chart the donut; the empty P&L section adds only one message."""
    views = [
        _manual_view(),
        _manual_view(id_="SAV-001", asset_type=AssetType.SAVINGS, name="Emergency", value="5000"),
    ]
    control = build_dashboard(views)
    assert _count_message(control) == 1


def test_priced_views_do_not_show_empty_state_message():
    """Normal rendering is unchanged when there is something to chart."""
    control = build_dashboard([_stock_view()])
    assert _count_message(control) == 0


# ---- 2. cards keep the same width behaviour with and without data


def test_page_column_stretches_children_in_empty_state():
    """The page Column stretches its cross axis so cards fill the available width."""
    page_column = _page_column(build_dashboard([]))
    assert page_column.horizontal_alignment == ft.CrossAxisAlignment.STRETCH


def test_cards_have_same_width_behaviour_empty_and_with_data():
    """Both cards are unstretched-by-hand, width-free Containers in a stretched Column either way."""
    empty_column = _page_column(build_dashboard([]))
    data_column = _page_column(build_dashboard([_stock_view()]))

    assert empty_column.horizontal_alignment == data_column.horizontal_alignment

    for column in (empty_column, data_column):
        charts_card = _charts_card(column)
        assets_card = _assets_card(column)
        for card in (charts_card, assets_card):
            # No hard-coded width or expand: the stretched parent decides the width.
            assert card.width is None
            assert card.expand is None
            # Same card chrome in both states.
            assert card.padding == 16
            assert card.border_radius == 12
        assert charts_card is not assets_card


def test_tracked_assets_card_present_in_empty_state():
    """The Tracked Assets card is still a sibling of the charts card when empty."""
    page_column = _page_column(build_dashboard([]))
    cards = _card_containers(page_column)
    assert len(cards) == 2
    assert _charts_card(page_column) in cards
    assert _assets_card(page_column) in cards


def test_no_expand_set_on_charts():
    """PieChart and BarChart never get expand=True; the fix is in the layout instead."""
    page_column = _page_column(build_dashboard([_stock_view(), _manual_view()]))
    charts = [c for c in _walk(page_column) if isinstance(c, (fch.PieChart, fch.BarChart))]
    assert len(charts) == 2
    for chart in charts:
        assert not chart.expand


# ---- 3. with data both charts still render


def test_priced_views_render_both_charts():
    """A stock/crypto holding gives the donut and the P&L chart."""
    page_column = _page_column(build_dashboard([_stock_view(), _stock_view(id_="TCS.NS", name="TCS")]))
    card = _charts_card(page_column)
    kinds = {type(c).__name__ for c in _walk(card) if isinstance(c, (fch.PieChart, fch.BarChart))}
    assert kinds == {"PieChart", "BarChart"}
