"""Tests for PortfolioService with PositionView returns."""

from datetime import datetime, timezone, timedelta
from decimal import Decimal

import pytest

from src.app_context import build_context
from src.models import AssetPosition, AssetType
from src.providers.mock import MockMarketDataProvider
from src.services.portfolio_service import PortfolioService
from src.services.position_view import PositionView
from src.errors import ProviderError


def test_refresh_positions_fresh_price(tmp_path):
    """Fresh price from cache returns fresh status."""
    db_path = tmp_path / "app.db"
    ctx = build_context(db_path=db_path, config_path=tmp_path / "config.toml", provider_name="mock")
    try:
        # Save a position with quantity
        from src.models import AssetPosition, AssetType
        ctx.portfolio_repo.save(
            AssetPosition(
                id="nippon-lc",
                asset_type=AssetType.STOCK,
                name="Nippon Large Cap Fund",
                invested_amount=Decimal("90000.00"),
                current_value=None,
                quantity=Decimal("100"),
            )
        )
        # Seed cache with fresh quote
        ctx.price_cache_repo.save_quote(
            "nippon-lc", Decimal("1136.67"), "INR",
            datetime.now(timezone.utc).isoformat(), "test"
        )
        
        service = PortfolioService(ctx.provider, cache=ctx.cache)
        views = service.refresh_positions(ctx.portfolio_repo.list())
        
        assert len(views) == 1
        view = views[0]
        assert view.status == "fresh"
        assert view.price == Decimal("1136.67")
        assert view.value == Decimal("113667.00")  # 100 * 1136.67
        assert view.fetched_at is not None
    finally:
        pass


def test_refresh_positions_stale_price(tmp_path, monkeypatch):
    """Stale cache price returns stale status when provider fails."""
    from datetime import timedelta
    db_path = tmp_path / "app.db"
    ctx = build_context(db_path=db_path, config_path=tmp_path / "config.toml", provider_name="mock")
    try:
        from src.models import AssetPosition, AssetType
        ctx.portfolio_repo.save(
            AssetPosition(
                id="btc-001",
                asset_type=AssetType.CRYPTO,
                name="Bitcoin",
                invested_amount=Decimal("50000.00"),
                current_value=None,
                quantity=Decimal("1"),
            )
        )
        # Seed cache with stale quote (fetched_at is old)
        old_time = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)
        ctx.price_cache_repo.save_quote(
            "btc-001", Decimal("62000.00"), "INR",
            old_time.isoformat(), "test"
        )
        
        # Make cache TTL very short so it's stale
        service = PortfolioService(ctx.provider, cache=ctx.cache)
        ctx.cache.ttl = timedelta(0)  # Make all entries stale
        
        # Make provider fail so stale cache is returned
        def boom(*args, **kwargs):
            raise RuntimeError("network down")
        monkeypatch.setattr(ctx.provider, "get_quotes", boom)
        
        views = service.refresh_positions(ctx.portfolio_repo.list())
        
        assert len(views) == 1
        view = views[0]
        assert view.status == "stale"
        assert view.price == Decimal("62000.00")
        assert view.value == Decimal("62000.00")
    finally:
        pass


def test_refresh_positions_unavailable_quantity_none(tmp_path):
    """Stock with quantity=None becomes unavailable."""
    db_path = tmp_path / "app.db"
    ctx = build_context(db_path=db_path, config_path=tmp_path / "config.toml", provider_name="mock")
    try:
        from src.models import AssetPosition, AssetType
        ctx.portfolio_repo.save(
            AssetPosition(
                id="infy",
                asset_type=AssetType.STOCK,
                name="Infosys",
                invested_amount=Decimal("10000.00"),
                current_value=None,
                quantity=None,  # No quantity
            )
        )
        
        service = PortfolioService(ctx.provider, cache=ctx.cache)
        views = service.refresh_positions(ctx.portfolio_repo.list())
        
        assert len(views) == 1
        view = views[0]
        assert view.status == "unavailable"
        assert view.price is None
        assert view.value is None
    finally:
        pass


def test_refresh_positions_unavailable_cold_cache_failure(tmp_path, monkeypatch):
    """Cold cache failure results in unavailable status."""
    db_path = tmp_path / "app.db"
    ctx = build_context(db_path=db_path, config_path=tmp_path / "config.toml", provider_name="mock")
    try:
        from src.models import AssetPosition, AssetType
        ctx.portfolio_repo.save(
            AssetPosition(
                id="reliance",
                asset_type=AssetType.STOCK,
                name="Reliance",
                invested_amount=Decimal("10000.00"),
                current_value=None,
                quantity=Decimal("10"),
            )
        )
        
        # Make provider fail and cache cold (no cached value)
        def boom(*args, **kwargs):
            raise ProviderError("network down")
        
        monkeypatch.setattr(ctx.provider, "get_quotes", boom)
        ctx.cache = None  # No cache to fall back to
        
        service = PortfolioService(ctx.provider, cache=ctx.cache)
        views = service.refresh_positions(ctx.portfolio_repo.list())
        
        assert len(views) == 1
        view = views[0]
        assert view.status == "unavailable"
        assert view.price is None
        assert view.value is None
    finally:
        pass


def test_refresh_positions_manual_assets(tmp_path):
    """Real estate and savings get manual status."""
    db_path = tmp_path / "app.db"
    ctx = build_context(db_path=db_path, config_path=tmp_path / "config.toml", provider_name="mock")
    try:
        from src.models import AssetPosition, AssetType
        ctx.portfolio_repo.save(
            AssetPosition(
                id="re-001",
                asset_type=AssetType.REAL_ESTATE,
                name="Apartment",
                invested_amount=Decimal("50000.00"),
                current_value=Decimal("75000.00"),
                quantity=None,
            )
        )
        ctx.portfolio_repo.save(
            AssetPosition(
                id="sav-001",
                asset_type=AssetType.SAVINGS,
                name="Emergency Fund",
                invested_amount=Decimal("30000.00"),
                current_value=None,
                quantity=None,
            )
        )
        
        service = PortfolioService(ctx.provider, cache=ctx.cache)
        views = service.refresh_positions(ctx.portfolio_repo.list())
        
        assert len(views) == 2
        re_view = next(v for v in views if v.position.asset_type.value == "real_estate")
        sav_view = next(v for v in views if v.position.asset_type.value == "savings")
        
        assert re_view.status == "manual"
        assert re_view.value == Decimal("75000.00")  # current_value set
        assert re_view.fetched_at is None
        
        assert sav_view.status == "manual"
        assert sav_view.value == Decimal("30000.00")  # falls back to invested_amount
        assert sav_view.fetched_at is None
    finally:
        pass


def test_refresh_positions_warm_cache_provider_failure(tmp_path, monkeypatch):
    """Warm cache with provider failure returns stale status."""
    from datetime import timedelta
    db_path = tmp_path / "app.db"
    ctx = build_context(db_path=db_path, config_path=tmp_path / "config.toml", provider_name="mock")
    try:
        from src.models import AssetPosition, AssetType
        ctx.portfolio_repo.save(
            AssetPosition(
                id="reliance",
                asset_type=AssetType.STOCK,
                name="Reliance",
                invested_amount=Decimal("10000.00"),
                current_value=None,
                quantity=Decimal("10"),
            )
        )
        # Seed cache with a stale value (older than TTL)
        old_time = datetime.now(timezone.utc) - timedelta(hours=1)
        ctx.price_cache_repo.save_quote(
            "reliance", Decimal("2500.00"), "INR",
            old_time.isoformat(), "test"
        )
        
        # Make provider fail
        def boom(*args, **kwargs):
            raise RuntimeError("network down")
        
        monkeypatch.setattr(ctx.provider, "get_quotes", boom)
        
        service = PortfolioService(ctx.provider, cache=ctx.cache)
        views = service.refresh_positions(ctx.portfolio_repo.list())
        
        assert len(views) == 1
        view = views[0]
        assert view.status == "stale"  # Warm cache returns stale on provider failure
        assert view.price == Decimal("2500.00")
    finally:
        pass