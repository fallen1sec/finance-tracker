"""Tests for record_daily_snapshot (5c-2). Temp DBs only, no network."""

import logging
from datetime import date, datetime, timezone
from decimal import Decimal

import pytest

from src.models import AssetPosition, AssetType
from src.services.position_view import PositionView
from src.services.snapshot_service import record_daily_snapshot
from src.storage import db
from src.storage.repositories import SnapshotRepo

SERVICE_LOGGER = "src.services.snapshot_service"
TODAY = date(2026, 11, 30)


def _repo(tmp_path) -> SnapshotRepo:
    db_path = tmp_path / "finance_tracker.db"
    db.open_database(db_path, backup=False)
    return SnapshotRepo(db_path)


def _stock_view(status="fresh", price="100.00", qty="10", pos_id="TEST.NS"):
    pos = AssetPosition(
        id=pos_id,
        asset_type=AssetType.STOCK,
        name="Test Asset",
        invested_amount=Decimal("800.00"),
        current_value=None,
        quantity=Decimal(qty),
    )
    if status == "unavailable":
        return PositionView(position=pos, price=None, value=None, fetched_at=None, status="unavailable")
    return PositionView(
        position=pos,
        price=Decimal(price),
        value=Decimal(price) * Decimal(qty),
        fetched_at=datetime(2026, 11, 30, 9, 30, tzinfo=timezone.utc),
        status=status,
    )


def _manual_view(value="5000.00"):
    pos = AssetPosition(
        id="MUMBAI-APT",
        asset_type=AssetType.REAL_ESTATE,
        name="Apartment",
        invested_amount=Decimal("4000.00"),
        current_value=Decimal(value),
        quantity=None,
    )
    return PositionView(position=pos, price=None, value=Decimal(value), fetched_at=None, status="manual")


def test_fresh_and_manual_views_save(tmp_path):
    repo = _repo(tmp_path)
    views = [_stock_view("fresh"), _manual_view()]
    assert record_daily_snapshot(views, repo, TODAY) == "saved_new"
    rows = repo.between("2026-11-01", "2026-11-30", bucket=0)
    assert len(rows) == 1
    assert rows[0].period == "2026-11-30"
    assert rows[0].value == Decimal("6000.00")


def test_empty_views_skip(tmp_path):
    repo = _repo(tmp_path)
    assert record_daily_snapshot([], repo, TODAY) == "skipped_no_positions"
    assert repo.between("2026-01-01", "2026-12-31", bucket=0) == []


def test_stale_view_skips(tmp_path):
    repo = _repo(tmp_path)
    views = [_stock_view("fresh"), _stock_view("stale", price="200.00", pos_id="OLD.NS")]
    assert record_daily_snapshot(views, repo, TODAY) == "skipped_incomplete"
    assert repo.between("2026-01-01", "2026-12-31", bucket=0) == []


def test_unavailable_view_skips(tmp_path):
    repo = _repo(tmp_path)
    views = [_stock_view("fresh"), _stock_view("unavailable", pos_id="GONE.NS")]
    assert record_daily_snapshot(views, repo, TODAY) == "skipped_incomplete"
    assert repo.between("2026-01-01", "2026-12-31", bucket=0) == []


def test_manual_only_portfolio_saves(tmp_path):
    repo = _repo(tmp_path)
    assert record_daily_snapshot([_manual_view("7500.00")], repo, TODAY) == "saved_new"
    rows = repo.between("2026-11-01", "2026-11-30", bucket=0)
    assert rows[0].value == Decimal("7500.00")


def test_second_call_same_day_reports_updated_one_row(tmp_path):
    repo = _repo(tmp_path)
    assert record_daily_snapshot([_stock_view("fresh", price="100.00")], repo, TODAY) == "saved_new"
    assert record_daily_snapshot([_stock_view("fresh", price="120.00")], repo, TODAY) == "saved_updated"
    rows = repo.between("2026-11-01", "2026-11-30", bucket=0)
    assert len(rows) == 1
    assert rows[0].value == Decimal("1200.00")


def test_incomplete_run_does_not_overwrite_saved_value(tmp_path):
    repo = _repo(tmp_path)
    assert record_daily_snapshot([_stock_view("fresh", price="100.00")], repo, TODAY) == "saved_new"
    # Later run the same day with a stale price: must skip, not overwrite.
    assert record_daily_snapshot([_stock_view("stale", price="55.00")], repo, TODAY) == "skipped_incomplete"
    rows = repo.between("2026-11-01", "2026-11-30", bucket=0)
    assert len(rows) == 1
    assert rows[0].value == Decimal("1000.00")


def test_logs_contain_no_value_digits_or_symbols(tmp_path, caplog):
    repo = _repo(tmp_path)
    with caplog.at_level(logging.INFO, logger=SERVICE_LOGGER):
        record_daily_snapshot([_stock_view("fresh", price="6042.17", qty="7", pos_id="RELIANCE.NS")], repo, TODAY)
        record_daily_snapshot([], repo, TODAY)
    messages = [r.getMessage() for r in caplog.records if r.name == SERVICE_LOGGER]
    assert messages == ["daily snapshot: saved_new", "daily snapshot: skipped_no_positions"]
    joined = " ".join(messages)
    assert not any(ch.isdigit() for ch in joined)
    assert "RELIANCE" not in joined.upper()
