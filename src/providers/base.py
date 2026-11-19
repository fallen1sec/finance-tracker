"""Abstract market data provider interface for the Finance Tracker."""

from abc import ABC, abstractmethod

from src.models import Quote


class MarketDataProvider(ABC):
    """Interface for fetching live market data.

    Implementations wrap a market data source (e.g. a free public API)
    and translate it into the common Quote shape used across the app.
    """

    @abstractmethod
    def get_quotes(self, symbols: list[str]) -> dict[str, Quote]:
        """Fetch the latest quotes for the given symbols.

        Returns:
            Mapping of symbol -> Quote. Symbols without available data
            may be absent from the mapping.
        """
        raise NotImplementedError
