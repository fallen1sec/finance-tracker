"""Feeds live market quotes into tracked asset positions and produces PositionView objects."""

import logging
from decimal import Decimal
from datetime import datetime
from typing import Optional

from src.errors import ProviderError
from src.models import AssetPosition, AssetType
from src.providers.base import MarketDataProvider
from src.services.position_view import PositionView
from src.services.valuation import holding_value

logger = logging.getLogger(__name__)


class PortfolioService:
    """Refreshes asset positions with latest quotes and produces PositionView objects.

    When a cache is supplied, quotes are fetched through it so the provider
    is only called for stale entries; without one, the provider is called
    directly for every symbol.

    Returns PositionView objects that contain the original position, the fetched
    price (per unit), total holding value, fetch timestamp, and freshness status.
    The original AssetPosition objects are never mutated.
    """

    def __init__(self, provider, cache=None) -> None:
        self.provider = provider
        self.cache = cache

    def refresh_positions(self, positions: list[AssetPosition]) -> list["PositionView"]:
        """Update stock/crypto positions with latest quotes and produce views.

        Real-estate and savings positions have no ticker symbol and are
        returned with their invested amount as the value and a "manual" status.
        With a cache, a symbol whose provider call failed gets a "stale" or
        "unavailable" status; without a cache, a total failure raises
        :class:`~src.errors.ProviderError`.
        """
        symbols = [
            p.id
            for p in positions
            if p.asset_type in (AssetType.STOCK, AssetType.CRYPTO)
        ]
        if not symbols:
            return self._create_views_without_refresh(positions)

        if self.cache is not None:
            return self._refresh_via_cache(positions)

        return self._refresh_via_provider(positions, symbols)

    def _create_views_without_refresh(self, positions: list[AssetPosition]) -> list["PositionView"]:
        """Create PositionView objects without attempting to refresh prices."""
        views = []
        for p in positions:
            if p.asset_type in (AssetType.REAL_ESTATE, AssetType.SAVINGS):
                value = p.current_value if p.current_value is not None else p.invested_amount
                views.append(PositionView(
                    position=p,
                    price=None,
                    value=value,
                    fetched_at=None,
                    status="manual"
                ))
            else:
                views.append(PositionView(
                    position=p,
                    price=None,
                    value=None,
                    fetched_at=None,
                    status="unavailable"
                ))
        return views

    def _refresh_via_provider(self, positions: list[AssetPosition], symbols: list[str]) -> list["PositionView"]:
        """Refresh prices directly from provider (no cache)."""
        try:
            quotes = self.provider.get_quotes(symbols)
        except ProviderError as exc:
            # Provider failed - return unavailable for all requested symbols
            views = []
            for p in positions:
                if p.asset_type in (AssetType.STOCK, AssetType.CRYPTO):
                    views.append(PositionView(
                        position=p,
                        price=None,
                        value=None,
                        fetched_at=None,
                        status="unavailable"
                    ))
                else:
                    value = p.current_value if p.current_value is not None else p.invested_amount
                    views.append(PositionView(
                        position=p,
                        price=None,
                        value=p.current_value if p.current_value is not None else p.invested_amount,
                        fetched_at=None,
                        status="manual"
                    ))
            return views
        
        if not quotes:
            raise ProviderError(f"provider returned no quotes for symbols: {symbols}")

        views = []
        for p in positions:
            if p.asset_type in (AssetType.STOCK, AssetType.CRYPTO):
                if p.id in quotes:
                    quote = quotes[p.id]
                    price = quote.price
                    fetched_at = quote.timestamp if quote.timestamp else datetime.now()
                    if p.quantity is not None:
                        value = holding_value(p.quantity, price)
                        views.append(PositionView(
                            position=p,
                            price=price,
                            value=value,
                            fetched_at=fetched_at,
                            status="fresh"
                        ))
                    else:
                        views.append(PositionView(
                            position=p,
                            price=None,
                            value=None,
                            fetched_at=None,
                            status="unavailable"
                        ))
                else:
                    views.append(PositionView(
                        position=p,
                        price=None,
                        value=None,
                        fetched_at=None,
                        status="unavailable"
                    ))
            else:
                value = p.current_value if p.current_value is not None else p.invested_amount
                views.append(PositionView(
                    position=p,
                    price=None,
                    value=value,
                    fetched_at=None,
                    status="manual"
                ))
        return views

    def _refresh_via_cache(self, positions: list[AssetPosition]) -> list["PositionView"]:
        """Refresh through the TTL cache.

        ``Cache.get_quote`` raises ``ProviderError`` only when the cache is
        cold and the provider failed; a warm cache already returns the stale
        value. A failure for one symbol must not blank the whole dashboard,
        so it is logged and that position gets an appropriate status.
        """
        views = []
        for p in positions:
            if p.asset_type in (AssetType.REAL_ESTATE, AssetType.SAVINGS):
                value = p.current_value if p.current_value is not None else p.invested_amount
                views.append(PositionView(
                    position=p,
                    price=None,
                    value=value,
                    fetched_at=None,
                    status="manual"
                ))
                continue

            try:
                cached = self.cache.get_quote(p.id)
            except ProviderError as exc:
                logger.warning("no quote available for %s: %s", p.id, exc)
                views.append(PositionView(
                    position=p,
                    price=None,
                    value=None,
                    fetched_at=None,
                    status="unavailable"
                ))
                continue

            if cached.is_stale:
                status = "stale"
            else:
                status = "fresh"

            if p.quantity is not None:
                value = holding_value(p.quantity, cached.quote)
                views.append(PositionView(
                    position=p,
                    price=cached.quote,
                    value=value,
                    fetched_at=cached.fetched_at,
                    status=status
                ))
            else:
                views.append(PositionView(
                    position=p,
                    price=None,
                    value=None,
                    fetched_at=None,
                    status="unavailable"
                ))

        return views