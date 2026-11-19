"""Chart adapter: the only place allowed to convert money Decimals to floats."""

from decimal import Decimal

from src.calculations import MONEY, ROUNDING


def to_chart_float(value: Decimal) -> float:
    """Quantize money to the display precision, then convert to float for charts."""
    return float(value.quantize(MONEY, rounding=ROUNDING))
