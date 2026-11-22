"""Market data provider registry."""

from src.providers.base import MarketDataProvider
from src.providers.mock import MockMarketDataProvider
from src.providers.yahoo import YahooFinanceProvider


PROVIDERS: dict[str, type[MarketDataProvider]] = {
    "mock": MockMarketDataProvider,
    "yahoo": YahooFinanceProvider,
}


def create_provider(name: str = "yahoo") -> MarketDataProvider:
    """Create a market data provider by name."""
    provider_class = PROVIDERS.get(name)
    if provider_class is None:
        raise ValueError(f"Unknown market data provider: {name}")
    return provider_class()


def register_provider(name: str, provider_class: type[MarketDataProvider]) -> None:
    """Register (or override) a market data provider."""
    PROVIDERS[name] = provider_class
