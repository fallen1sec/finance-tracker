"""Chart adapter: the only place allowed to convert money Decimals to floats."""

from decimal import Decimal

from src.calculations import MONEY, ROUNDING


def to_chart_float(value: Decimal) -> float:
    """Quantize money to the display precision, then convert to float for charts."""
    return float(value.quantize(MONEY, rounding=ROUNDING))


def axis_position_to_float(position: int) -> float:
    """Convert an int chart axis position to a float for flet-charts.

    Axis positions are integers, not money, so they are not quantized;
    this is the only non-money float conversion in the app.
    """
    return float(position)
