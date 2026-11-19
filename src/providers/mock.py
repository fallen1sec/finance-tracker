"""Mock market data provider used for offline baselines and testing."""

import random
from decimal import Decimal, ROUND_HALF_UP

from src.models import Quote
from src.providers.base import MarketDataProvider

MONEY = Decimal("0.01")
ROUNDING = ROUND_HALF_UP


class MockMarketDataProvider(MarketDataProvider):
    """Fluctuating mock prices so the UI can be exercised without network."""

    def __init__(self, base_prices: dict[str, Decimal] | None = None) -> None:
        raw = base_prices or {}
        self._base_prices = {str(symbol): Decimal(str(price)) for symbol, price in raw.items()}
        self._prices: dict[str, Decimal] = dict(self._base_prices)
        self._prev_prices: dict[str, Decimal] = dict(self._base_prices)

    def _next_price(self, symbol: str) -> Decimal:
        base = self._base_prices.get(symbol, Decimal("100.0"))
        noise = Decimal(str(random.uniform(-0.05, 0.05)))
        price = (base * (1 + noise)).quantize(MONEY, rounding=ROUND_HALF_UP)
        price = max(price, Decimal("0.01"))
        self._prices[symbol] = price
        return price

    def get_quotes(self, symbols: list[str]) -> dict[str, Quote]:
        quotes: dict[str, Quote] = {}
        for symbol in symbols:
            price = self._next_price(symbol)
            prev = self._prev_prices.get(symbol, price)
            quotes[symbol] = Quote(
                symbol=symbol,
                price=price,
                change=price - prev,
                change_pct=((price - prev) / prev * 100) if prev else Decimal("0.0"),
                timestamp=None,
            )
            self._prev_prices[symbol] = price
        return quotes
