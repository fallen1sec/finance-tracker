"""Tests for AssetPosition model including quantity field."""

from decimal import Decimal

import pytest

from src.errors import FinanceTrackerError
from src.models import AssetPosition, AssetType


def test_asset_position_quantity_none_allowed():
    """quantity = None is allowed."""
    pos = AssetPosition(
        id="test",
        asset_type=AssetType.STOCK,
        name="Test",
        invested_amount=Decimal("1000"),
        quantity=None,
    )
    assert pos.quantity is None


def test_asset_position_quantity_positive_allowed():
    """quantity positive Decimal is allowed."""
    pos = AssetPosition(
        id="test",
        asset_type=AssetType.STOCK,
        name="Test",
        invested_amount=Decimal("1000"),
        quantity=Decimal("10.5"),
    )
    assert pos.quantity == Decimal("10.5")


def test_asset_position_quantity_zero_raises():
    """quantity = 0 raises FinanceTrackerError."""
    with pytest.raises(FinanceTrackerError):
        AssetPosition(
            id="test",
            asset_type=AssetType.STOCK,
            name="Test",
            invested_amount=Decimal("1000"),
            quantity=Decimal("0"),
        )


def test_asset_position_quantity_negative_raises():
    """quantity negative raises FinanceTrackerError."""
    with pytest.raises(FinanceTrackerError):
        AssetPosition(
            id="test",
            asset_type=AssetType.STOCK,
            name="Test",
            invested_amount=Decimal("1000"),
            quantity=Decimal("-1"),
        )


def test_asset_position_quantity_nan_raises():
    """quantity NaN raises FinanceTrackerError."""
    with pytest.raises(FinanceTrackerError):
        AssetPosition(
            id="test",
            asset_type=AssetType.STOCK,
            name="Test",
            invested_amount=Decimal("1000"),
            quantity=Decimal("NaN"),
        )


def test_asset_position_quantity_infinity_raises():
    """quantity Infinity raises FinanceTrackerError."""
    with pytest.raises(FinanceTrackerError):
        AssetPosition(
            id="test",
            asset_type=AssetType.STOCK,
            name="Test",
            invested_amount=Decimal("1000"),
            quantity=Decimal("Infinity"),
        )


def test_asset_position_quantity_minus_infinity_raises():
    """quantity -Infinity raises FinanceTrackerError."""
    with pytest.raises(FinanceTrackerError):
        AssetPosition(
            id="test",
            asset_type=AssetType.STOCK,
            name="Test",
            invested_amount=Decimal("1000"),
            quantity=Decimal("-Infinity"),
        )