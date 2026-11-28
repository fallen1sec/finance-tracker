"""Tests for PortfolioService with PositionView returns."""

import logging
from datetime import datetime, timezone, timedelta
from decimal import Decimal

import pytest

from src.app_context import build_context
from src.models import AssetPosition, AssetType, Quote
from src.providers.base import MarketDataProvider
from src.providers.mock import MockMarketDataProvider
from src.services.portfolio_service import PortfolioService
from src.services.position_view import PositionView
from src.errors import ProviderError

SERVICE_LOGGER = "src.services.portfolio_service"


class StubProvider(MarketDataProvider):
    """Deterministic provider for exercising the no-cache path."""

    def __init__(self, quotes=None, error=None):
        self.quotes = quotes if quotes is not None else {}
        self.error = error

    def get_quotes(self, symbols):
        if self.error is not None:
            raise self.error
        return dict(self.quotes)


def make_stock(pos_id="infy", qty=Decimal("10"), asset_type=AssetType.STOCK):
    return AssetPosition(
        id=pos_id,
        asset_type=asset_type,
        name=pos_id.title(),
        invested_amount=Decimal("10000.00"),
        current_value=None,
        quantity=qty,
    )


def make_realestate(pos_id="flat", value=Decimal("750000.00")):
    return AssetPosition(
        id=pos_id,
        asset_type=AssetType.REAL_ESTATE,
        name="Apartment",
        invested_amount=Decimal("500000.00"),
        current_value=value,
        quantity=None,
    )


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


# ---- 5b-1b: no symbols in logs, no naive datetimes, consistent no-cache path


def service_warnings(caplog):
    """Warning messages emitted by PortfolioService itself."""
    return [
        r.getMessage()
        for r in caplog.records
        if r.name == SERVICE_LOGGER and r.levelno == logging.WARNING
    ]


def test_point1_cache_path_logs_failure_count_not_symbols(tmp_path, monkeypatch, caplog):
    """Cold-cache failures log one count line; the symbol never reaches the log."""
    ctx = build_context(db_path=tmp_path / "app.db", config_path=tmp_path / "config.toml", provider_name="mock")
    ctx.portfolio_repo.save(make_stock("reliance-india", Decimal("10")))
    ctx.portfolio_repo.save(make_stock("tcs-limited", Decimal("5"), asset_type=AssetType.CRYPTO))

    def boom(*args, **kwargs):
        # Even a symbol-bearing ProviderError must not leak into logs.
        raise ProviderError("failed to fetch quote for reliance-india")

    monkeypatch.setattr(ctx.provider, "get_quotes", boom)
    service = PortfolioService(ctx.provider, cache=ctx.cache)

    with caplog.at_level(logging.WARNING, logger=SERVICE_LOGGER):
        views = service.refresh_positions(ctx.portfolio_repo.list())

    assert [v.status for v in views] == ["unavailable", "unavailable"]
    warnings = service_warnings(caplog)
    assert warnings == ["no quote available for 2 positions"]
    assert "reliance" not in " ".join(warnings).lower()
    assert "tcs" not in " ".join(warnings).lower()


def test_point1_no_cache_path_logs_count_not_symbols(caplog):
    """No-cache failure logs counts only, never the symbols list."""
    positions = [make_stock("reliance-india"), make_stock("btc-holdings", asset_type=AssetType.CRYPTO)]
    service = PortfolioService(StubProvider(quotes={}), cache=None)

    with caplog.at_level(logging.WARNING, logger=SERVICE_LOGGER):
        views = service.refresh_positions(positions)

    assert [v.status for v in views] == ["unavailable", "unavailable"]
    warnings = service_warnings(caplog)
    assert warnings == ["provider returned no usable quotes for 2 symbols"]
    assert "reliance" not in " ".join(warnings).lower()
    assert "btc" not in " ".join(warnings).lower()


def test_point2_aware_timestamp_is_fresh():
    """A timezone-aware quote timestamp yields "fresh" with that timestamp."""
    ts = datetime(2026, 11, 28, 10, 30, tzinfo=timezone.utc)
    provider = StubProvider(quotes={"infy": Quote(symbol="infy", price=Decimal("1500.50"), timestamp=ts)})
    service = PortfolioService(provider, cache=None)

    views = service.refresh_positions([make_stock("infy", Decimal("10"))])

    assert views[0].status == "fresh"
    assert views[0].price == Decimal("1500.50")
    assert views[0].value == Decimal("15005.00")
    assert views[0].fetched_at == ts
    assert views[0].fetched_at.tzinfo is not None


def test_point2_missing_timestamp_is_unavailable():
    """Quote without a timestamp no longer gets datetime.now(): it is unavailable."""
    provider = StubProvider(quotes={"infy": Quote(symbol="infy", price=Decimal("1500.50"), timestamp=None)})
    service = PortfolioService(provider, cache=None)

    views = service.refresh_positions([make_stock("infy", Decimal("10"))])

    assert views[0].status == "unavailable"
    assert views[0].fetched_at is None
    assert views[0].price is None
    assert views[0].value is None


def test_point2_naive_timestamp_is_unavailable():
    """Naive provider timestamps are never surfaced as fetched_at."""
    naive = datetime(2026, 11, 28, 10, 30)  # no tzinfo
    provider = StubProvider(quotes={"infy": Quote(symbol="infy", price=Decimal("1500.50"), timestamp=naive)})
    service = PortfolioService(provider, cache=None)

    views = service.refresh_positions([make_stock("infy"), make_realestate()])

    assert [(v.position.id, v.status) for v in views] == [("infy", "unavailable"), ("flat", "manual")]
    for v in views:
        assert v.fetched_at is None or v.fetched_at.tzinfo is not None


def test_point2_no_cache_path_never_reports_stale():
    """The no-cache path only produces fresh/unavailable/manual, never stale."""
    ts = datetime(2026, 11, 28, 10, 30, tzinfo=timezone.utc)
    provider = StubProvider(quotes={
        "good": Quote(symbol="good", price=Decimal("100.00"), timestamp=ts),
        "no-ts": Quote(symbol="no-ts", price=Decimal("100.00"), timestamp=None),
    })
    service = PortfolioService(provider, cache=None)
    positions = [
        make_stock("good"),
        make_stock("no-ts"),
        make_stock("missing-symbol"),
        make_realestate(),
    ]

    views = service.refresh_positions(positions)

    assert [v.status for v in views] == ["fresh", "unavailable", "unavailable", "manual"]
    assert "stale" not in {v.status for v in views}


def test_point3_provider_error_and_empty_result_agree(tmp_path, caplog):
    """No-cache: raising ProviderError and returning {} must produce identical views."""
    positions = [make_stock("reliance-india", Decimal("4")), make_realestate("flat")]
    svc_error = PortfolioService(
        StubProvider(error=ProviderError("failed to fetch quote for reliance-india")), cache=None
    )
    svc_empty = PortfolioService(StubProvider(quotes={}), cache=None)

    def snapshot(views):
        return [(v.position.id, v.status, v.price, v.value, v.fetched_at) for v in views]

    with caplog.at_level(logging.WARNING, logger=SERVICE_LOGGER):
        views_error = svc_error.refresh_positions(list(positions))
        views_empty = svc_empty.refresh_positions(list(positions))

    assert snapshot(views_error) == snapshot(views_empty)
    assert snapshot(views_error) == [
        ("reliance-india", "unavailable", None, None, None),
        ("flat", "manual", None, Decimal("750000.00"), None),
    ]
    # Manual positions still included; exactly two count-only log lines.
    assert service_warnings(caplog) == [
        "provider returned no usable quotes for 1 symbols",
        "provider returned no usable quotes for 1 symbols",
    ]
    assert "reliance" not in " ".join(service_warnings(caplog)).lower()
    # The failure must be visible as a status even though nothing is raised.
    assert all(v.status != "stale" for v in views_error)


def test_point3_empty_result_no_longer_raises():
    """Regression: an empty quotes dict used to raise ProviderError with symbols."""
    service = PortfolioService(StubProvider(quotes={}), cache=None)
    views = service.refresh_positions([make_stock("reliance-india")])
    assert len(views) == 1
    assert views[0].status == "unavailable"