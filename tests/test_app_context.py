"""Commit 5a tests: startup wiring of config, database, repos, cache."""

from decimal import Decimal
from pathlib import Path

import pytest

from src.app_context import build_context, load_config_with_fallback
from src.config import DEFAULTS
from src.models import AssetPosition, AssetType
from src.storage import db
from src.services.position_view import PositionView


def test_build_context_wires_everything(tmp_path):
    db_path = tmp_path / "app.db"
    ctx = build_context(
        db_path=db_path, config_path=tmp_path / "config.toml",
        provider_name="mock",
    )
    try:
        assert ctx.config == DEFAULTS
        assert ctx.config_error is None
        assert ctx.cache.ttl.total_seconds() == DEFAULTS.price_ttl_minutes * 60
        assert ctx.portfolio_repo.list() == []
        # DB schema exists
        conn = db.get_connection(db_path)
        try:
            version = conn.execute("PRAGMA user_version").fetchone()[0]
            assert version > 0
        finally:
            conn.close()
    finally:
        pass


def test_build_context_uses_config_ttl(tmp_path):
    db_path = tmp_path / "app.db"
    config_file = tmp_path / "config.toml"
    config_file.write_text("price_ttl_minutes = 42\n", encoding="utf-8")
    ctx = build_context(db_path=db_path, config_path=config_file, provider_name="mock")
    try:
        assert ctx.cache.ttl.total_seconds() == 42 * 60
    finally:
        pass


def test_malformed_config_falls_back_with_message(tmp_path):
    db_path = tmp_path / "app.db"
    config_file = tmp_path / "config.toml"
    original = "price_ttl_minutes = 0\n"
    config_file.write_text(original, encoding="utf-8")
    config, error = load_config_with_fallback(config_file)
    assert config == DEFAULTS
    assert error is not None and "price_ttl_minutes" in error
    # The user's file must never be rewritten by a failed load.
    assert config_file.read_text(encoding="utf-8") == original


def test_valid_config_has_no_error(tmp_path):
    db_path = tmp_path / "app.db"
    config_file = tmp_path / "config.toml"
    config_file.write_text("price_ttl_minutes = 5\n", encoding="utf-8")
    config, error = load_config_with_fallback(config_file)
    assert config.price_ttl_minutes == 5
    assert error is None


def test_context_position_round_trip(tmp_path):
    """Positions saved through the repo are reloaded from disk exactly."""
    db_path = tmp_path / "app.db"
    ctx = build_context(db_path=db_path, config_path=tmp_path / "config.toml", provider_name="mock")
    try:
        ctx.portfolio_repo.save(
            AssetPosition(
                id="infy",
                asset_type=AssetType.STOCK,
                name="Infosys",
                invested_amount=Decimal("10000.00"),
                current_value=Decimal("12345.67"),
                quantity=Decimal("10"),
            )
        )
    finally:
        pass

    ctx2 = build_context(db_path=db_path, config_path=tmp_path / "config.toml", provider_name="mock")
    try:
        positions = ctx2.portfolio_repo.list()
        assert len(positions) == 1
        assert positions[0].invested_amount == Decimal("10000.00")
        assert positions[0].current_value == Decimal("12345.67")
        assert not isinstance(positions[0].current_value, float)
        assert positions[0].quantity == Decimal("10")
    finally:
        pass


def test_build_context_leaves_all_tables_empty(tmp_path):
    """A freshly opened database must have zero rows in every application table."""
    db_path = tmp_path / "app.db"
    ctx = build_context(db_path=db_path, config_path=tmp_path / "config.toml", provider_name="mock")
    try:
        conn = db.get_connection(db_path)
        try:
            tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")}
            expected_tables = {"portfolio_positions", "price_cache", "news_items", "settings"}
            assert expected_tables <= tables
            for table in expected_tables:
                count = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                assert count == 0
        finally:
            conn.close()
    finally:
        pass


def test_startup_does_not_insert_positions_on_read_only_list(tmp_path):
    """Startup reads from the portfolio repo without writing new rows."""
    db_path = tmp_path / "app.db"
    ctx = build_context(db_path=db_path, config_path=tmp_path / "config.toml", provider_name="mock")
    try:
        initial_count = ctx.portfolio_repo.list()
        assert initial_count == []

        second_count = ctx.portfolio_repo.list()
        assert second_count == []
    finally:
        pass


def test_build_dashboard_empty_positions_does_not_raise():
    """Building the dashboard with an empty position list must be safe."""
    from src.ui.dashboard import build_dashboard
    from src.services.position_view import PositionView

    control = build_dashboard([])
    assert control is not None


def test_main_does_not_import_sample_positions():
    """The startup module must not pull SAMPLE_POSITIONS into production wiring."""
    import pathlib
    from src.ui.dashboard import SAMPLE_POSITIONS as _kept_for_demo

    main_file = pathlib.Path(__file__).resolve().parent.parent / "main.py"
    text = main_file.read_text(encoding="utf-8")
    assert "SAMPLE_POSITIONS" not in text