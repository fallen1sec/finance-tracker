"""SQLite database connection, migration management, and backups."""

import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from src.errors import StorageError

LATEST_USER_VERSION = 4
MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"
MIGRATIONS: list[tuple[int, str]] = [
    (1, "001_initial_schema.sql"),
    (2, "002_add_settings_and_snapshots.sql"),
    (3, "003_add_news_items.sql"),
    (4, "004_add_quantity_to_positions.sql"),
]


def get_db_path() -> Path:
    """Return the platformdirs-based database file location."""
    from platformdirs import user_data_dir

    return Path(user_data_dir("finance-tracker")) / "finance_tracker.db"


def get_connection(db_path: Optional[Path] = None) -> sqlite3.Connection:
    """Open a SQLite connection with storage-critical PRAGMAs applied."""
    path = Path(db_path) if db_path is not None else get_db_path()
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    conn = sqlite3.connect(str(path), timeout=30.0, isolation_level=None)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=30000")
    for candidate in (path, Path(str(path) + "-wal"), Path(str(path) + "-shm")):
        if candidate.exists():
            os.chmod(candidate, 0o600)
    return conn


def _execute_script(conn: sqlite3.Connection, script: str) -> None:
    """Execute a migration script statement-by-statement.

    Statement splitting uses ``sqlite3.complete_statement`` because
    ``executescript`` would implicitly commit a pending transaction and break
    migration atomicity. Statements are accumulated until the buffer ends
    with a complete statement.
    """
    buffer = ""
    for char in script:
        buffer += char
        if char == ";" and sqlite3.complete_statement(buffer):
            text = buffer.strip()
            if text:
                conn.execute(text)
            buffer = ""
    remainder = buffer.strip()
    if remainder:
        raise StorageError(f"incomplete migration script: {remainder}")


def apply_migration(conn: sqlite3.Connection, version: int, filename: str) -> None:
    """Apply a single migration inside a BEGIN IMMEDIATE transaction."""
    sql = (MIGRATIONS_DIR / filename).read_text(encoding="utf-8")
    conn.execute("BEGIN IMMEDIATE")
    try:
        _execute_script(conn, sql)
        conn.execute(f"PRAGMA user_version = {version}")
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    applied = conn.execute("PRAGMA user_version").fetchone()[0]
    if applied != version:
        raise StorageError(f"migration {version} did not land; user_version is {applied}")


def backup_database(conn: sqlite3.Connection, source_version: int, db_path: Path) -> Path:
    """Create a dated backup via the sqlite3 backup API, verify, and prune."""
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    backup_path = db_path.parent / f"{db_path.stem}_backup_{timestamp}_v{source_version}.db"
    dest = sqlite3.connect(str(backup_path))
    try:
        conn.backup(dest)
    finally:
        dest.close()
    os.chmod(backup_path, 0o600)
    check = sqlite3.connect(str(backup_path))
    try:
        integrity = check.execute("PRAGMA integrity_check").fetchone()[0]
        check_version = check.execute("PRAGMA user_version").fetchone()[0]
    finally:
        check.close()
    if integrity != "ok" or check_version != source_version:
        raise StorageError(f"backup verification failed: integrity={integrity} version={check_version}")
    backups = sorted(
        db_path.parent.glob(f"{db_path.stem}_backup_*.db"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    for old in backups[10:]:
        old.unlink()
    return backup_path


def open_database(
    db_path: Optional[Path] = None,
    backup: bool = True,
) -> sqlite3.Connection:
    """Open the database, refuse future versions, back up, and migrate.

    When ``backup=True`` (default), a dated backup is created before pending
    migrations. When ``backup=False``, the backup step is skipped; all other
    steps (version check, atomic migration, chmod) are unchanged.
    """
    path = Path(db_path) if db_path is not None else get_db_path()
    conn = get_connection(path)
    try:
        current_version = conn.execute("PRAGMA user_version").fetchone()[0]
        if current_version > LATEST_USER_VERSION:
            raise StorageError(
                f"refusing to open database at version {current_version}; "
                f"latest known version is {LATEST_USER_VERSION}"
            )
        pending = sorted((m for m in MIGRATIONS if m[0] > current_version), key=lambda m: m[0])
        if pending:
            if backup:
                backup_database(conn, source_version=current_version, db_path=path)
            for version, filename in pending:
                apply_migration(conn, version, filename)
    except Exception:
        conn.close()
        raise
    return conn
