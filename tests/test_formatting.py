"""Tests for UI display wording in src/ui/formatting.py."""

from decimal import Decimal

from src.ui.formatting import (
    excluded_holdings_note,
    pnl_percentage_label,
    stale_totals_note,
)


def test_excluded_holdings_note_singular():
    """One excluded holding uses the singular wording."""
    assert (
        excluded_holdings_note(1)
        == "1 holding has no price and is excluded from totals"
    )


def test_excluded_holdings_note_plural():
    """Multiple excluded holdings use the plural wording."""
    assert (
        excluded_holdings_note(3)
        == "3 holdings have no price and are excluded from totals"
    )


def test_excluded_holdings_note_none_when_zero():
    """No note when nothing is excluded."""
    assert excluded_holdings_note(0) is None


def test_stale_totals_note():
    assert stale_totals_note() == "Totals include stale prices"


def test_pnl_percentage_label_hidden_when_none():
    """P&L% label is None when total_invested is 0 (hidden in UI)."""
    assert pnl_percentage_label(None) is None


def test_pnl_percentage_label():
    assert pnl_percentage_label(Decimal("12.3")) == "12.3% all-time"
