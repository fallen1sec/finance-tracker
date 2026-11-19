"""Live market data provider backed by a free public API (yfinance)."""

from decimal import Decimal

from src.models import Quote
from src.providers.base import MarketDataProvider


class YahooFinanceProvider(MarketDataProvider):
    """Fetches latest quotes via yfinance (free, no API key required)."""

    def get_quotes(self, symbols: list[str]) -> dict[str, Quote]:
        import yfinance as yf  # optional heavy dependency, imported lazily

        quotes: dict[str, Quote] = {}
        for symbol in symbols:
            ticker = yf.Ticker(symbol)
            price = Decimal(str(ticker.fast_info.get("lastPrice") or 0.0))
            if price <= 0:
                continue
            prev_close = Decimal(str(ticker.fast_info.get("prevClose") or price))
            if prev_close <= 0:
                prev_close = price
            quotes[symbol] = Quote(
                symbol=symbol,
                price=price,
                change=price - prev_close,
                change_pct=(price - prev_close) / prev_close * 100 if prev_close else Decimal("0.0"),
            )
        return quotes
