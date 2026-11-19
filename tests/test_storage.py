"""Commit 1 tests: SQLite storage DB, migrations, backup, STRICT schema."""

import sqlite3
import stat
from decimal import Decimal

import pytest

from src.errors import StorageError
from src.storage import db
from src.storage.money import from_paise, to_paise


def test_fresh_db_reaches_latest_version(tmp_path):
    conn = db.open_database(tmp_path / "finance_tracker.db")
    try:
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        assert version == db.LATEST_USER_VERSION
        tables = {
            row[0]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        }
        assert {"portfolio_positions", "price_cache", "news_items"} <= tables
    finally:
        conn.close()


def test_backup_created_and_verified_before_upgrade(tmp_path):
    db_path = tmp_path / "finance_tracker.db"
    conn = sqlite3.connect(str(db_path))
    conn.close()  # empty database at user_version 0

    conn = db.open_database(db_path)
    try:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == db.LATEST_USER_VERSION
    finally:
        conn.close()

    backups = sorted(
        tmp_path.glob("finance_tracker_backup_*.db"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    assert len(backups) == 1
    backup_path = backups[0]
    backup_conn = sqlite3.connect(str(backup_path))
    try:
        assert backup_conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert backup_conn.execute("PRAGMA user_version").fetchone()[0] == 0
    finally:
        backup_conn.close()
    assert stat.S_IMODE(backup_path.stat().st_mode) == 0o600


def test_mid_migration_failure_rolls_back_cleanly(tmp_path, monkeypatch):
    migrations_dir = tmp_path / "migrations"
    migrations_dir.mkdir()
    (migrations_dir / "001_initial_schema.sql").write_text(
        "CREATE TABLE portfolio_positions (id TEXT PRIMARY KEY); "
        "INSERT INTO does_not_exist VALUES (1);",
        encoding="utf-8",
    )
    monkeypatch.setattr(db, "MIGRATIONS_DIR", migrations_dir)
    monkeypatch.setattr(db, "MIGRATIONS", [(1, "001_initial_schema.sql")])

    conn = db.get_connection(tmp_path / "fail.db")
    with pytest.raises(sqlite3.Error):
        db.apply_migration(conn, 1, "001_initial_schema.sql")
    assert conn.execute("PRAGMA user_version").fetchone()[0] == 0
    conn.close()


def test_strict_rejects_float_in_paise_column(tmp_path):
    conn = db.open_database(tmp_path / "finance_tracker.db")
    try:
        with pytest.raises(sqlite3.Error):
            conn.execute(
                "INSERT INTO portfolio_positions "
                "(id, asset_type, name, invested_paise, created_at, updated_at) "
                "VALUES ('x', 'stock', 'Test', ?, '2026-01-01', '2026-01-01')",
                (1.5,),
            )
    finally:
        conn.close()


def test_open_database_refuses_newer_version(tmp_path):
    db_path = tmp_path / "finance_tracker.db"
    conn = sqlite3.connect(str(db_path))
    conn.execute("PRAGMA user_version = " + str(db.LATEST_USER_VERSION + 1))
    conn.commit()
    conn.close()
    with pytest.raises(StorageError):
        db.open_database(db_path)


def test_to_paise_from_paise_roundtrip():
    for value in (Decimal("0"), Decimal("0.01"), Decimal("2500.00"), Decimal("123.45")):
        assert from_paise(to_paise(value)) == value
    with pytest.raises(ValueError):
        to_paise(Decimal("1.005"))


def test_db_and_backup_files_mode_600(tmp_path):
    db_path = tmp_path / "finance_tracker.db"
    conn = db.open_database(db_path)
    try:
        assert stat.S_IMODE(db_path.stat().st_mode) == 0o600
    finally:
        conn.close()
    backups = sorted(tmp_path.glob("finance_tracker_backup_*.db"))
    assert len(backups) == 1
    assert stat.S_IMODE(backups[0].stat().st_mode) == 0o600


def test_fresh_db_creates_no_backup(tmp_path):
    db_path = tmp_path / "finance_tracker.db"
    conn = db.open_database(db_path)
    try:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == db.LATEST_USER_VERSION
    finally:
        conn.close()
    first = sorted(tmp_path.glob("finance_tracker_backup_*.db"))
    conn = db.open_database(db_path)
    try:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == db.LATEST_USER_VERSION
    finally:
        conn.close()
    second = sorted(tmp_path.glob("finance_tracker_backup_*.db"))
    assert second == first


def test_get_db_path_uses_data_dir_not_config_dir():
    """Verify DB path uses platformdirs user_data_dir, not user_config_dir."""
    from pathlib import Path
    from src.storage.db import get_db_path
    from platformdirs import user_data_dir, user_config_dir

    db_path = get_db_path()
    assert db_path == Path(user_data_dir("finance-tracker")) / "finance_tracker.db"
    assert not str(db_path).startswith(str(Path(user_config_dir("finance-tracker")) / "finance_tracker.db"))


def test_data_dir_created_with_mode_700(tmp_path):
    """The data directory must be created with mode 0o700."""
    data_dir = tmp_path / "finance-tracker-data"
    db_path = data_dir / "finance_tracker.db"
    
    conn = db.get_connection(db_path)
    try:
        assert data_dir.exists()
        assert stat.S_IMODE(data_dir.stat().st_mode) == 0o700
    finally:
        conn.close()


def test_open_database_backup_false_refuses_newer_version(tmp_path):
    """open_database with backup=False still refuses future versions."""
    db_path = tmp_path / "finance_tracker.db"
    conn = sqlite3.connect(str(db_path))
    conn.execute("PRAGMA user_version = " + str(db.LATEST_USER_VERSION + 1))
    conn.commit()
    conn.close()
    with pytest.raises(StorageError):
        db.open_database(db_path, backup=False)


def test_migration_004_adds_quantity_column(tmp_path, monkeypatch):
    """v3 database with existing row upgrades to v4, quantity is NULL, backup created."""
    # Create a v3 database (user_version = 3) with a position row
    db_path = tmp_path / "finance_tracker.db"
    conn = sqlite3.connect(str(db_path))
    conn.execute("""
        CREATE TABLE portfolio_positions (
            id TEXT PRIMARY KEY,
            asset_type TEXT NOT NULL CHECK (asset_type IN ('stock', 'crypto', 'real_estate', 'savings')),
            name TEXT NOT NULL,
            invested_paise INTEGER NOT NULL CHECK (invested_paise >= 0),
            current_value_paise INTEGER,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            CHECK (current_value_paise IS NULL OR current_value_paise >= 0)
        ) STRICT;
    """)
    conn.execute("""
        INSERT INTO portfolio_positions
        (id, asset_type, name, invested_paise, current_value_paise, created_at, updated_at)
        VALUES ('test-stock', 'stock', 'Test Stock', 100000, 120000, '2026-01-01', '2026-01-01')
    """)
    conn.execute("PRAGMA user_version = 3")
    conn.commit()
    conn.close()

    # Now open with full migrations (v1->v2->v3->v4)
    conn = db.open_database(db_path)
    try:
        # Should have upgraded to v4
        assert conn.execute("PRAGMA user_version").fetchone()[0] == db.LATEST_USER_VERSION
        
        # quantity_dec column should exist
        cols = [row[1] for row in conn.execute("PRAGMA table_info(portfolio_positions)")]
        assert "quantity_dec" in cols
        
        # Existing row should have NULL quantity_dec
        row = conn.execute("SELECT quantity_dec FROM portfolio_positions WHERE id = 'test-stock'").fetchone()
        assert row[0] is None
        
        # Original data preserved
        row = conn.execute("SELECT id, asset_type, name, invested_paise, current_value_paise FROM portfolio_positions WHERE id = 'test-stock'").fetchone()
        assert row[0] == "test-stock"
        assert row[1] == "stock"
        assert row[2] == "Test Stock"
        assert row[3] == 100000
        assert row[4] == 120000
    finally:
        conn.close()
    
    # Backup should have been created at v3
    backups = list(tmp_path.glob("finance_tracker_backup_*_v3.db"))
    assert len(backups) == 1
    backup_conn = sqlite3.connect(str(backups[0]))
    try:
        assert backup_conn.execute("PRAGMA user_version").fetchone()[0] == 3
        # quantity_dec should NOT exist in backup (it's v3)
        cols = [row[1] for row in backup_conn.execute("PRAGMA table_info(portfolio_positions)")]
        assert "quantity_dec" not in cols
    finally:
        backup_conn.close()


def test_open_database_refuses_newer_version_v4(tmp_path):
    """open_database refuses DB with user_version > 4."""
    db_path = tmp_path / "finance_tracker.db"
    conn = sqlite3.connect(str(db_path))
    conn.execute("PRAGMA user_version = 5")
    conn.commit()
    conn.close()
    from src.errors import StorageError
    with pytest.raises(StorageError):
        db.open_database(db_path)
