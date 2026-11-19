"""Commit 3 tests: TTL price cache behavior."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from src.errors import ProviderError
from src.models import Quote
from src.storage import db
from src.storage.cache import Cache
from src.storage.repositories import PriceCacheRepo


class FakeClock:
    def __init__(self) -> None:
        self._now = datetime(2026, 11, 4, 12, 0, tzinfo=timezone.utc)

    def now(self) -> datetime:
        return self._now


class FakeProvider:
    def __init__(self) -> None:
        self.calls = 0
        self.price = Decimal("100")
        self.now = datetime(2026, 11, 4, 12, 0, tzinfo=timezone.utc)

    def get_quotes(self, symbols):
        self.calls += 1
        quotes = {}
        for symbol in symbols:
            quotes[symbol] = Quote(
                symbol=symbol,
                price=self.price,
                change=Decimal("0"),
                change_pct=Decimal("0"),
                timestamp=self.now,
            )
        return quotes


class FailingProvider:
    def __init__(self) -> None:
        self.calls = 0

    def get_quotes(self, symbols):
        self.calls += 1
        raise RuntimeError("network down")


def _open(tmp_path):
    db_path = tmp_path / "finance_tracker.db"
    db.open_database(db_path, backup=False)
    repo = PriceCacheRepo(db_path)
    return db_path, repo


def test_cache_fresh_serves_without_provider_calls(tmp_path):
    clock = FakeClock()
    provider = FakeProvider()
    db_path, repo = _open(tmp_path)
    cache = Cache(repo, provider, ttl=timedelta(hours=1), clock=clock)
    try:
        repo.save_quote("nippon-lc", Decimal("100"), "INR", clock.now().isoformat(), "test")
        result = cache.get_quote("nippon-lc")
        assert result.quote == Decimal("100")
        assert result.is_stale is False
        assert provider.calls == 0
    finally:
        pass  # repos close their own connections


def test_cache_stale_refreshes_and_updates(tmp_path):
    clock = FakeClock()
    provider = FakeProvider()
    db_path, repo = _open(tmp_path)
    cache = Cache(repo, provider, ttl=timedelta(minutes=5), clock=clock)
    try:
        repo.save_quote("nippon-lc", Decimal("100"), "INR", clock.now().isoformat(), "test")
        clock._now = datetime(2026, 11, 4, 18, 0, tzinfo=timezone.utc)
        provider.price = Decimal("101")
        result = cache.get_quote("nippon-lc")
        assert provider.calls == 1
        assert result.is_stale is False
        assert result.quote == Decimal("101")
        assert repo.get("nippon-lc").price == Decimal("101")
    finally:
        pass


def test_cache_provider_failure_with_warm_cache_returns_stale(tmp_path):
    clock = FakeClock()
    provider = FailingProvider()
    db_path, repo = _open(tmp_path)
    cache = Cache(repo, provider, ttl=timedelta(minutes=5), clock=clock)
    try:
        repo.save_quote("nippon-lc", Decimal("100"), "INR", clock.now().isoformat(), "test")
        clock._now = datetime(2026, 11, 4, 18, 0, tzinfo=timezone.utc)
        result = cache.get_quote("nippon-lc")
        assert result.is_stale is True
        assert result.quote == Decimal("100")
        assert result.fetched_at == datetime(2026, 11, 4, 12, 0, tzinfo=timezone.utc)
        assert provider.calls == 1
    finally:
        pass


def test_cache_provider_failure_with_cold_cache_raises(tmp_path):
    db_path, repo = _open(tmp_path)
    cache = Cache(repo, FailingProvider(), ttl=timedelta(minutes=5), clock=FakeClock())
    try:
        with pytest.raises(ProviderError):
            cache.get_quote("unknown-sym")
    finally:
        pass


class BugProvider:
    """Provider raising an exception that is NOT a provider-failure type."""

    def get_quotes(self, symbols):
        raise TypeError("provider bug, not an outage")


def test_cache_unexpected_provider_bug_propagates(tmp_path):
    """A provider raising a non-outage exception must not be swallowed."""
    clock = FakeClock()
    db_path, repo = _open(tmp_path)
    cache = Cache(repo, BugProvider(), ttl=timedelta(minutes=5), clock=clock)
    try:
        stale = clock.now() - timedelta(hours=1)
        repo.save_quote("nippon-lc", Decimal("100"), "INR", stale.isoformat(), "test")
        with pytest.raises(TypeError):
            cache.get_quote("nippon-lc")
    finally:
        pass


def test_migration_003_applies_on_v2_db_with_backup(tmp_path, monkeypatch):
    monkeypatch.setattr(
        db,
        "MIGRATIONS",
        [(1, "001_initial_schema.sql"), (2, "002_add_settings_and_snapshots.sql")],
    )
    conn = db.open_database(tmp_path / "finance_tracker.db")
    conn.close()
    monkeypatch.setattr(
        db,
        "MIGRATIONS",
        [
            (1, "001_initial_schema.sql"),
            (2, "002_add_settings_and_snapshots.sql"),
            (3, "003_add_news_items.sql"),
            (4, "004_add_quantity_to_positions.sql"),
        ],
    )
    conn = db.open_database(tmp_path / "finance_tracker.db")
    try:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == db.LATEST_USER_VERSION
    finally:
        conn.close()
    backups = list(tmp_path.glob("finance_tracker_backup_*.db"))
    # v2 -> v3 creates v2 backup, v3 -> v4 creates v3 backup
    # We should have a v2 backup
    v2_backups = [b for b in backups if b.name.endswith("_v2.db")]
    assert len(v2_backups) == 1