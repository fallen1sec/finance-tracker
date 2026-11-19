"""Minor-unit (paise) money helpers for the storage layer."""

from decimal import Decimal


def to_paise(value: Decimal) -> int:
    """Convert a major-unit Decimal amount to integer paise.

    The conversion is exact and never rounds. Raises ``ValueError`` when the
    Decimal is not exactly representable in whole paise (more than two decimal
    places).
    """
    if not isinstance(value, Decimal):
        raise TypeError(f"expected Decimal, got {type(value).__name__}")
    if value.as_tuple().exponent < -2:
        raise ValueError(f"amount {value} is not a whole number of paise")
    return int(value.scaleb(2))


def from_paise(paise: int) -> Decimal:
    """Convert integer paise back to a major-unit Decimal."""
    return Decimal(paise).scaleb(-2)
