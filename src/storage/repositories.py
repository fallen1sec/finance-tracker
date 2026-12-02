"""Repository layer for the Finance Tracker storage."""

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Optional

from src.errors import StorageError
from src.models import AssetPosition, AssetType, Quote
from src.storage import db
from src.storage.money import from_paise, to_paise


@dataclass
class Snapshot:
    """A point-in-time portfolio value."""

    period: str
    value: Decimal


class PortfolioRepo:
    """Repository for the portfolio_positions table."""

    def __init__(self, db_path=None) -> None:
        self._db_path = db_path

    def _get_conn(self):
        return db.get_connection(self._db_path)

    def save(self, position: AssetPosition) -> None:
        """Overwrites any existing id silently; user-facing forms must use add()/update() instead."""
        conn = self._get_conn()
        try:
            now = datetime.now(timezone.utc).isoformat()
            quantity_str = format(position.quantity, "f") if position.quantity is not None else None
            conn.execute(
                """
                INSERT INTO portfolio_positions
                    (id, asset_type, name, invested_paise, current_value_paise, quantity_dec, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    asset_type = excluded.asset_type,
                    name = excluded.name,
                    invested_paise = excluded.invested_paise,
                    current_value_paise = excluded.current_value_paise,
                    quantity_dec = excluded.quantity_dec,
                    updated_at = excluded.updated_at
                """,
                (
                    position.id,
                    position.asset_type.value,
                    position.name,
                    to_paise(position.invested_amount),
                    to_paise(position.current_value) if position.current_value is not None else None,
                    format(position.quantity, "f") if position.quantity is not None else None,
                    now,
                    now,
                ),
            )
        finally:
            conn.close()

    def add(self, position: AssetPosition) -> None:
        """Insert a new holding, refusing to silently overwrite an existing id.

        A single INSERT ... ON CONFLICT DO NOTHING statement is atomic, so a
        concurrent add of the same id cannot slip through a check-then-write
        gap. Raises StorageError with a message that carries no position data.
        """
        conn = self._get_conn()
        try:
            now = datetime.now(timezone.utc).isoformat()
            cursor = conn.execute(
                """
                INSERT INTO portfolio_positions
                    (id, asset_type, name, invested_paise, current_value_paise, quantity_dec, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO NOTHING
                """,
                (
                    position.id,
                    position.asset_type.value,
                    position.name,
                    to_paise(position.invested_amount),
                    to_paise(position.current_value) if position.current_value is not None else None,
                    format(position.quantity, "f") if position.quantity is not None else None,
                    now,
                    now,
                ),
            )
            if cursor.rowcount == 0:
                raise StorageError("a holding with this symbol already exists")
        finally:
            conn.close()

    def update(self, position: AssetPosition) -> None:
        """Update an existing holding by id and asset_type.

        Never rewrites id, asset_type or created_at. Raises StorageError when
        no matching row exists; the message carries no position data.
        """
        conn = self._get_conn()
        try:
            now = datetime.now(timezone.utc).isoformat()
            cursor = conn.execute(
                """
                UPDATE portfolio_positions
                SET name = ?, invested_paise = ?, current_value_paise = ?,
                    quantity_dec = ?, updated_at = ?
                WHERE id = ? AND asset_type = ?
                """,
                (
                    position.name,
                    to_paise(position.invested_amount),
                    to_paise(position.current_value) if position.current_value is not None else None,
                    format(position.quantity, "f") if position.quantity is not None else None,
                    now,
                    position.id,
                    position.asset_type.value,
                ),
            )
            if cursor.rowcount == 0:
                raise StorageError("holding not found")
        finally:
            conn.close()

    def get(self, position_id: str) -> Optional[AssetPosition]:
        conn = self._get_conn()
        try:
            row = conn.execute(
                "SELECT id, asset_type, name, invested_paise, current_value_paise, quantity_dec, created_at, updated_at "
                "FROM portfolio_positions WHERE id = ?",
                (position_id,),
            ).fetchone()
            if row is None:
                return None
            quantity = None
            if row[5] is not None:
                quantity = Decimal(row[5])
            return AssetPosition(
                id=row[0],
                asset_type=AssetType(row[1]),
                name=row[2],
                invested_amount=from_paise(row[3]),
                current_value=from_paise(row[4]) if row[4] is not None else None,
                quantity=quantity,
            )
        finally:
            conn.close()

    def list(self) -> list[AssetPosition]:
        conn = self._get_conn()
        try:
            rows = conn.execute(
                "SELECT id, asset_type, name, invested_paise, current_value_paise, quantity_dec, created_at, updated_at "
                "FROM portfolio_positions ORDER BY name"
            ).fetchall()
            return [self._to_position(row) for row in rows]
        finally:
            conn.close()

    def delete(self, position_id: str) -> bool:
        conn = self._get_conn()
        try:
            cursor = conn.execute(
                "DELETE FROM portfolio_positions WHERE id = ?",
                (position_id,),
            )
            return cursor.rowcount > 0
        finally:
            conn.close()

    def _to_position(self, row) -> AssetPosition:
        quantity = None
        if row[5] is not None:
            quantity = Decimal(row[5])
        return AssetPosition(
            id=row[0],
            asset_type=AssetType(row[1]),
            name=row[2],
            invested_amount=from_paise(row[3]),
            current_value=from_paise(row[4]) if row[4] is not None else None,
            quantity=quantity,
        )


class PriceCacheRepo:
    """Repository for the price_cache table."""

    def __init__(self, db_path=None) -> None:
        self._db_path = db_path

    def _get_conn(self):
        return db.get_connection(self._db_path)

    def save_quote(self, symbol: str, price: Decimal, currency: str, fetched_at: str, source: str) -> None:
        conn = self._get_conn()
        try:
            conn.execute(
                """
                INSERT INTO price_cache (symbol, price_dec, currency, fetched_at, source)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(symbol) DO UPDATE SET
                    price_dec = excluded.price_dec,
                    currency = excluded.currency,
                    fetched_at = excluded.fetched_at,
                    source = excluded.source
                """,
                (symbol, format(price, "f"), currency, fetched_at, source),
            )
        finally:
            conn.close()

    def get(self, symbol: str) -> Optional[Quote]:
        conn = self._get_conn()
        try:
            row = conn.execute(
                "SELECT symbol, price_dec, currency, fetched_at, source FROM price_cache WHERE symbol = ?",
                (symbol,),
            ).fetchone()
            if row is None:
                return None
            fetched_at = None
            if row[3]:
                fetched_at = datetime.fromisoformat(row[3])
            return Quote(
                symbol=row[0],
                price=Decimal(str(row[1])),
                change=Decimal("0"),
                change_pct=Decimal("0"),
                timestamp=fetched_at,
            )
        finally:
            conn.close()

    def list(self) -> list[Quote]:
        conn = self._get_conn()
        try:
            rows = conn.execute(
                "SELECT symbol, price_dec, currency, fetched_at, source FROM price_cache ORDER BY symbol"
            ).fetchall()
            quotes: list[Quote] = []
            for row in rows:
                fetched_at = None
                if row[3]:
                    fetched_at = datetime.fromisoformat(row[3])
                quotes.append(
                    Quote(
                        symbol=row[0],
                        price=Decimal(str(row[1])),
                        change=Decimal("0"),
                        change_pct=Decimal("0"),
                        timestamp=fetched_at,
                    )
                )
            return quotes
        finally:
            conn.close()


class SettingsRepo:
    """Repository for the settings key-value table."""

    def __init__(self, db_path=None) -> None:
        self._db_path = db_path

    def _get_conn(self):
        return db.get_connection(self._db_path)

    def save(self, key: str, value: str) -> None:
        conn = self._get_conn()
        try:
            conn.execute(
                "INSERT INTO settings (key, value) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, value),
            )
        finally:
            conn.close()

    def get(self, key: str) -> Optional[str]:
        conn = self._get_conn()
        try:
            row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
            return None if row is None else row[0]
        finally:
            conn.close()

    def list(self) -> dict[str, str]:
        conn = self._get_conn()
        try:
            rows = conn.execute("SELECT key, value FROM settings").fetchall()
            return {row[0]: row[1] for row in rows}
        finally:
            conn.close()


class SnapshotRepo:
    """Repository for the snapshots table."""

    def __init__(self, db_path=None) -> None:
        self._db_path = db_path

    def _get_conn(self):
        return db.get_connection(self._db_path)

    def save(self, snapshots: list[Snapshot]) -> None:
        conn = self._get_conn()
        try:
            now = datetime.now(timezone.utc).isoformat()
            conn.executemany(
                "INSERT INTO snapshots (period_start, value_dec, created_at) VALUES (?, ?, ?)",
                [(s.period, format(s.value, "f"), now) for s in snapshots],
            )
        finally:
            conn.close()

    def upsert_day(self, period: str, value: Decimal) -> str:
        """Insert or update the single snapshot row for one day.

        Connections run in autocommit mode, so the check and the write are
        wrapped in one explicit BEGIN IMMEDIATE transaction. Returns
        "updated" when a row with this period_start exists (value_dec and
        created_at are replaced) and "inserted" otherwise.
        """
        conn = self._get_conn()
        success = False
        try:
            conn.execute("BEGIN IMMEDIATE")
            now = datetime.now(timezone.utc).isoformat()
            row = conn.execute(
                "SELECT id FROM snapshots WHERE period_start = ? LIMIT 1",
                (period,),
            ).fetchone()
            if row is not None:
                conn.execute(
                    "UPDATE snapshots SET value_dec = ?, created_at = ? WHERE id = ?",
                    (format(value, "f"), now, row[0]),
                )
                outcome = "updated"
            else:
                conn.execute(
                    "INSERT INTO snapshots (period_start, value_dec, created_at) VALUES (?, ?, ?)",
                    (period, format(value, "f"), now),
                )
                outcome = "inserted"
            conn.commit()
            success = True
            return outcome
        finally:
            if not success:
                conn.rollback()
            conn.close()

    def between(self, start: str, end: str, bucket: int) -> list[Snapshot]:
        conn = self._get_conn()
        try:
            start_date = date.fromisoformat(start)
            rows = conn.execute(
                "SELECT period_start, value_dec FROM snapshots WHERE period_start >= ? AND period_start <= ? ORDER BY period_start",
                (start, end),
            ).fetchall()
            results: list[Snapshot] = []
            bucket_start: Optional[date] = None
            value: Optional[Decimal] = None
            for period_start, value_dec in rows:
                current = date.fromisoformat(period_start)
                bucket_start_date = (
                    current if bucket <= 0 else start_date + timedelta(days=((current - start_date).days // bucket) * bucket)
                )
                if value is None or bucket_start_date != bucket_start:
                    if value is not None:
                        results.append(Snapshot(period=bucket_start.isoformat(), value=value))
                    bucket_start = bucket_start_date
                value = Decimal(str(value_dec))
            if value is not None:
                results.append(Snapshot(period=bucket_start.isoformat(), value=value))
            return results
        finally:
            conn.close()