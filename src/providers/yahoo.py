"""Live market data provider backed by a free public API (yfinance)."""

from decimal import Decimal

from src.errors import ProviderError
from src.models import Quote
from src.providers.base import MarketDataProvider

#: Real yfinance fast_info keys (inspected from the installed yfinance 1.8.0).
_LAST_PRICE_KEY = "lastPrice"
_PREVIOUS_CLOSE_KEY = "previousClose"
_CURRENCY_KEY = "currency"


class YahooFinanceProvider(MarketDataProvider):
    """Fetches latest quotes via yfinance (free, no API key required).

    Only INR-denominated quotes are returned. Symbols quoted in any other
    currency are skipped (they become "unavailable"); prices are never
    converted. yfinance/network failures are wrapped per symbol as
    :class:`~src.errors.ProviderError`.
    """

    def get_quotes(self, symbols: list[str]) -> dict[str, Quote]:
        import yfinance as yf  # optional heavy dependency, imported lazily

        quotes: dict[str, Quote] = {}
        for symbol in symbols:
            try:
                ticker = yf.Ticker(symbol)
                fast_info = ticker.fast_info
                currency = fast_info.get(_CURRENCY_KEY)
                if currency != "INR":
                    continue
                price = Decimal(str(fast_info.get(_LAST_PRICE_KEY) or 0.0))
                if price <= 0:
                    continue
                prev_close = Decimal(str(fast_info.get(_PREVIOUS_CLOSE_KEY) or price))
                if prev_close <= 0:
                    prev_close = price
                quotes[symbol] = Quote(
                    symbol=symbol,
                    price=price,
                    change=price - prev_close,
                    change_pct=(price - prev_close) / prev_close * 100 if prev_close else Decimal("0.0"),
                )
            except Exception as exc:
                # Never include the symbol in the message: it is logged
                # by callers, and logs must not contain symbols.
                raise ProviderError("failed to fetch quote") from exc
        return quotes
