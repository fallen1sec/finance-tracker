"""TTL-based price cache layer for the Finance Tracker."""

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Optional

from src.errors import ProviderError
from src.models import Quote
from src.providers.base import MarketDataProvider
from src.storage.repositories import PriceCacheRepo

logger = logging.getLogger(__name__)

DEFAULT_TTL = timedelta(minutes=15)

# yfinance imports lazily and surfaces network/parsing problems as OSError,
# RuntimeError, KeyError, arithmetic or value errors. Anything else from a
# provider is a bug and must propagate rather than be treated as an outage.
PROVIDER_FAILURE_ERRORS = (
    ProviderError,
    OSError,
    RuntimeError,
    KeyError,
    ArithmeticError,
    ValueError,
)


@dataclass
class CachedQuote:
    """Cached market quote with freshness metadata."""

    quote: Decimal
    fetched_at: datetime
    is_stale: bool = False


class SystemClock:
    """System UTC clock used when no custom clock is injected."""

    def now(self) -> datetime:
        return datetime.now(timezone.utc)


class Cache:
    """TTL cache over a market data provider, backed by the price cache repo."""

    def __init__(
        self,
        price_cache_repo: PriceCacheRepo,
        provider: MarketDataProvider,
        ttl: Optional[timedelta] = None,
        clock=None,
    ) -> None:
        self.price_cache_repo = price_cache_repo
        self.provider = provider
        self.ttl = DEFAULT_TTL if ttl is None else ttl
        self.clock = clock if clock is not None else SystemClock()

    def get_quote(self, symbol: str):
        cached = self._load(symbol)
        now = self.clock.now()
        if cached is not None and (now - cached.fetched_at) <= self.ttl:
            return CachedQuote(quote=cached.quote, fetched_at=cached.fetched_at, is_stale=False)
        try:
            quotes = self.provider.get_quotes([symbol])
        except PROVIDER_FAILURE_ERRORS as exc:
            # Log only the exception type: neither the symbol nor str(exc)
            # may reach the logs, because provider messages can embed symbols.
            logger.warning(
                "market data provider fetch failed: %s",
                type(exc).__name__,
            )
            if cached is not None:
                return CachedQuote(quote=cached.quote, fetched_at=cached.fetched_at, is_stale=True)
            raise ProviderError("market provider failed")
        quote = quotes.get(symbol)
        if quote is None:
            if cached is not None:
                return CachedQuote(quote=cached.quote, fetched_at=cached.fetched_at, is_stale=True)
            raise ProviderError("provider returned no quote")
        fetched_at = quote.timestamp or now
        self.price_cache_repo.save_quote(symbol, quote.price, "INR", fetched_at.isoformat(), "cache")
        return CachedQuote(quote=quote.price, fetched_at=fetched_at, is_stale=False)

    def _load(self, symbol: str):
        quote = self.price_cache_repo.get(symbol)
        if quote is None or quote.price is None:
            return None
        return CachedQuote(
            quote=quote.price,
            fetched_at=quote.timestamp or datetime.now(timezone.utc),
            is_stale=False,
        )
