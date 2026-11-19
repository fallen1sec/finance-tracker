"""Valuation helpers for the Finance Tracker.

Pure functions for computing holding values from quantity and price.
"""

from decimal import Decimal

from src.calculations import MONEY, ROUNDING


def holding_value(quantity: Decimal, price_per_unit: Decimal) -> Decimal:
    """Compute total holding value = quantity * price_per_unit.

    The result is quantized to two decimal places using the standard
    monetary rounding rule (ROUND_HALF_UP).
    """
    return (quantity * price_per_unit).quantize(MONEY, rounding=ROUNDING)