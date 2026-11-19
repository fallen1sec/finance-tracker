"""Tests for valuation helpers."""

from decimal import Decimal

import pytest

from src.services.valuation import holding_value


def test_holding_value_basic():
    """10 shares at 123.45 = 1234.50."""
    assert holding_value(Decimal("10"), Decimal("123.45")) == Decimal("1234.50")


def test_holding_value_fractional_quantity():
    """0.5 shares at 2000 = 1000.00."""
    assert holding_value(Decimal("0.5"), Decimal("2000")) == Decimal("1000.00")


def test_holding_value_rounding_half_up():
    """3 x 0.335 = 1.005 -> 1.01 (ROUND_HALF_UP)."""
    assert holding_value(Decimal("3"), Decimal("0.335")) == Decimal("1.01")


def test_holding_value_no_float():
    """Verify no float is used in the computation."""
    # If float were used, 3 * 0.335 might be 1.004999999...
    # Our implementation uses pure Decimal, so it should be exact
    result = holding_value(Decimal("3"), Decimal("0.335"))
    assert isinstance(result, Decimal)
    assert result == Decimal("1.01")


def test_holding_value_more_precision():
    """Test with higher precision inputs."""
    assert holding_value(Decimal("0.00012345"), Decimal("1000")) == Decimal("0.12")
    assert holding_value(Decimal("10.0001"), Decimal("100.001")) == Decimal("1000.02")


def test_holding_value_zero_price():
    """Zero price yields zero."""
    assert holding_value(Decimal("10"), Decimal("0")) == Decimal("0")