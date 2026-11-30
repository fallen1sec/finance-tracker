"""Commit 2 tests: repository layer round-trips and behavior."""

from decimal import Decimal
from pathlib import Path

import pytest

from src.models import AssetPosition, AssetType
from src.storage import db
from src.storage.repositories import (
    PortfolioRepo,
    PriceCacheRepo,
    SettingsRepo,
    SnapshotRepo,
    Snapshot,
)


def _open_db(tmp_path) -> Path:
    """Create a DB file and return its path, ensuring schema is initialized."""
    db_path = tmp_path / "finance_tracker.db"
    db.open_database(db_path, backup=False)
    return db_path


def test_portfolio_repo_roundtrip_exact_decimal(tmp_path):
    db_path = _open_db(tmp_path)
    repo = PortfolioRepo(db_path)
    positions = [
        AssetPosition(
            id="nippon-lc",
            asset_type=AssetType.STOCK,
            name="Nippon Large Cap Fund",
            invested_amount=Decimal("90000.00"),
            current_value=Decimal("113667.29"),
        ),
        AssetPosition(
            id="sav-001",
            asset_type=AssetType.SAVINGS,
            name="Emergency Fund",
            invested_amount=Decimal("30000.00"),
            current_value=Decimal("30000.00"),
        ),
    ]
    for position in positions:
        repo.save(position)
    loaded = {p.id: p for p in repo.list()}
    assert set(loaded) == {"nippon-lc", "sav-001"}
    nippon = loaded["nippon-lc"]
    assert nippon.invested_amount == Decimal("90000.00")
    assert nippon.current_value == Decimal("113667.29")
    assert nippon.total_return == Decimal("23667.29")
    emergency = loaded["sav-001"]
    assert emergency.invested_amount == Decimal("30000.00")
    assert emergency.current_value == Decimal("30000.00")


def test_repositories_never_return_float(tmp_path):
    db_path = _open_db(tmp_path)
    repo = PortfolioRepo(db_path)
    repo.save(
        AssetPosition(
            id="btc-001",
            asset_type=AssetType.CRYPTO,
            name="Bitcoin",
            invested_amount=Decimal("50000.00"),
            current_value=Decimal("62000.00"),
        )
    )
    loaded = repo.list()
    assert loaded
    for position in loaded:
        assert isinstance(position.invested_amount, Decimal)
        assert isinstance(position.current_value, Decimal)


def test_price_cache_repo_roundtrip(tmp_path):
    db_path = _open_db(tmp_path)
    repo = PriceCacheRepo(db_path)
    repo.save_quote("nippon-lc", Decimal("123.45"), "INR", "2026-11-03T00:00:00Z", "yahoo")
    quote = repo.get("nippon-lc")
    assert quote is not None
    assert quote.price == Decimal("123.45")


def test_snapshot_repo_between_buckets(tmp_path):
    db_path = _open_db(tmp_path)
    repo = SnapshotRepo(db_path)
    repo.save(
        [
            Snapshot(period="2026-01-01", value=Decimal("100")),
            Snapshot(period="2026-01-11", value=Decimal("110")),
        ]
    )
    snapshots = repo.between("2026-01-01", "2026-12-31", bucket=10)
    assert len(snapshots) == 2
    assert snapshots[0].value == Decimal("100")
    assert snapshots[1].value == Decimal("110")


def _snapshot_row_count(db_path) -> int:
    conn = db.get_connection(db_path)
    try:
        return conn.execute("SELECT COUNT(*) FROM snapshots").fetchone()[0]
    finally:
        conn.close()


def test_snapshot_repo_upsert_day_insert_then_update(tmp_path):
    """First call inserts, second call same day updates; exactly one row."""
    db_path = _open_db(tmp_path)
    repo = SnapshotRepo(db_path)
    assert repo.upsert_day("2026-11-30", Decimal("123456.78")) == "inserted"
    assert repo.upsert_day("2026-11-30", Decimal("130000.50")) == "updated"
    assert _snapshot_row_count(db_path) == 1
    rows = repo.between("2026-11-01", "2026-11-30", bucket=0)
    assert len(rows) == 1
    assert rows[0].value == Decimal("130000.50")
    assert isinstance(rows[0].value, Decimal)


def test_snapshot_repo_upsert_day_different_days_give_two_rows(tmp_path):
    db_path = _open_db(tmp_path)
    repo = SnapshotRepo(db_path)
    assert repo.upsert_day("2026-11-29", Decimal("100.00")) == "inserted"
    assert repo.upsert_day("2026-11-30", Decimal("110.00")) == "inserted"
    assert _snapshot_row_count(db_path) == 2


def test_snapshot_repo_upsert_day_value_plain_decimal_text(tmp_path):
    """Stored value is format(value, 'f') text that reads back exactly."""
    db_path = _open_db(tmp_path)
    repo = SnapshotRepo(db_path)
    repo.upsert_day("2026-11-30", Decimal("99999999.05"))
    conn = db.get_connection(db_path)
    try:
        raw = conn.execute(
            "SELECT value_dec FROM snapshots WHERE period_start = ?", ("2026-11-30",)
        ).fetchone()[0]
    finally:
        conn.close()
    assert raw == "99999999.05"


def test_settings_repo_roundtrip(tmp_path):
    db_path = _open_db(tmp_path)
    repo = SettingsRepo(db_path)
    repo.save("theme", "dark")
    assert repo.get("theme") == "dark"
    assert repo.list() == {"theme": "dark"}


def test_portfolio_repo_quantity_roundtrip(tmp_path):
    """Quantity round-trips exactly: fractional and None."""
    db_path = _open_db(tmp_path)
    repo = PortfolioRepo(db_path)
    
    # Fractional quantity
    repo.save(
        AssetPosition(
            id="btc-001",
            asset_type=AssetType.CRYPTO,
            name="Bitcoin",
            invested_amount=Decimal("50000.00"),
            current_value=Decimal("62000.00"),
            quantity=Decimal("0.5"),
        )
    )
    # None quantity
    repo.save(
        AssetPosition(
            id="re-001",
            asset_type=AssetType.REAL_ESTATE,
            name="Apartment",
            invested_amount=Decimal("5000000.00"),
            current_value=Decimal("7500000.00"),
            quantity=None,
        )
    )
    
    loaded = {p.id: p for p in repo.list()}
    
    btc = loaded["btc-001"]
    assert btc.quantity is not None
    assert btc.quantity == Decimal("0.5")
    
    re = loaded["re-001"]
    assert re.quantity is None