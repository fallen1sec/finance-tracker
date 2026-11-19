"""Money helper tests: Hypothesis paise round-trip."""

from decimal import Decimal

from hypothesis import given, strategies as st

from src.storage.money import from_paise, to_paise


@given(paise=st.integers(min_value=0, max_value=10**12))
def test_paise_roundtrip_property(paise: int) -> None:
    value = from_paise(paise)
    assert to_paise(value) == paise
    assert isinstance(value, Decimal)
