"""Tests for the --demo flag and demo mode."""

import pathlib

import pytest

from src.app_context import build_context
from src.models import AssetType
from src.storage import db
from src.ui.dashboard import build_dashboard


def _collect_texts(control) -> list[str]:
    """Collect every ft.Text value in the control tree."""
    import flet as ft

    values: list[str] = []
    if isinstance(control, ft.Text):
        values.append(control.value or "")
    content = getattr(control, "content", None)
    if content is not None:
        values.extend(_collect_texts(content))
    for child in getattr(control, "controls", []) or []:
        values.extend(_collect_texts(child))
    return values


def test_demo_uses_temp_paths(tmp_path):
    """Demo mode uses temp dirs for both DB and config, not the real data dir."""
    db_path = tmp_path / "demo.db"
    config_path = tmp_path / "config.toml"
    ctx = build_context(
        db_path=db_path, config_path=config_path, demo_mode=True, provider_name="mock"
    )
    try:
        assert ctx.demo_mode is True
        assert str(ctx.portfolio_repo._db_path).startswith(str(tmp_path))
        # DB schema is migrated
        conn = db.get_connection(db_path)
        try:
            version = conn.execute("PRAGMA user_version").fetchone()[0]
            assert version > 0
        finally:
            conn.close()
    finally:
        pass


def test_demo_db_not_real_data_dir(tmp_path):
    """Demo DB path is under tmp_path, not the platformdirs real location."""
    db_path = tmp_path / "demo.db"
    config_path = tmp_path / "config.toml"
    ctx = build_context(
        db_path=db_path, config_path=config_path, demo_mode=True, provider_name="mock"
    )
    try:
        real_db = db.get_db_path()
        assert str(db_path) != str(real_db)
        assert not str(db_path).startswith(str(real_db.parent))
    finally:
        pass


def test_seed_demo_positions_only_in_demo_db(tmp_path):
    """Seed positions are written to the demo DB only; normal DB untouched."""
    from main import DEMO_POSITIONS, seed_demo_positions

    db_path = tmp_path / "demo.db"
    ctx = build_context(
        db_path=db_path, config_path=tmp_path / "config.toml", demo_mode=True, provider_name="mock"
    )
    seed_demo_positions(db_path)

    positions = ctx.portfolio_repo.list()
    assert len(positions) == len(DEMO_POSITIONS)

    # One stock has quantity None
    infy = [p for p in positions if p.id == "INFY.NS"]
    assert len(infy) == 1
    assert infy[0].quantity is None

    # Stocks use NSE symbols with .NS suffix
    stock_symbols = [p.id for p in positions if p.asset_type == AssetType.STOCK]
    assert all(s.endswith(".NS") for s in stock_symbols)

    # One crypto, one real estate, one savings
    crypto = [p for p in positions if p.asset_type == AssetType.CRYPTO]
    real_estate = [p for p in positions if p.asset_type == AssetType.REAL_ESTATE]
    savings = [p for p in positions if p.asset_type == AssetType.SAVINGS]
    assert len(crypto) == 1
    assert len(real_estate) == 1
    assert len(savings) == 1


def test_normal_mode_db_is_empty(tmp_path):
    """Normal (non-demo) mode starts with an empty database."""
    db_path = tmp_path / "app.db"
    ctx = build_context(db_path=db_path, config_path=tmp_path / "config.toml", provider_name="mock")
    try:
        assert ctx.demo_mode is False
        assert ctx.portfolio_repo.list() == []
    finally:
        pass


def test_normal_mode_does_not_call_seed_demo_positions():
    """run_app only seeds demo positions inside the --demo branch."""
    main_file = pathlib.Path(__file__).resolve().parent.parent / "main.py"
    text = main_file.read_text(encoding="utf-8")
    demo_branch = text.index("if args.demo:")
    seed_call = text.index("seed_demo_positions(db_path)")
    assert seed_call > demo_branch


def test_demo_mode_label_exists_in_ui():
    """The DEMO MODE label text is defined in the UI layer."""
    dashboard_file = (
        pathlib.Path(__file__).resolve().parent.parent / "src" / "ui" / "dashboard.py"
    )
    text = dashboard_file.read_text(encoding="utf-8")
    assert "DEMO MODE" in text


def test_build_dashboard_demo_mode_shows_label():
    """build_dashboard with demo_mode=True includes the DEMO MODE label."""
    control = build_dashboard([], demo_mode=True)
    assert "DEMO MODE" in _collect_texts(control)


def test_build_dashboard_normal_mode_hides_label():
    """build_dashboard without demo_mode does not include the DEMO MODE label."""
    control = build_dashboard([], demo_mode=False)
    assert "DEMO MODE" not in _collect_texts(control)


def test_demo_position_count_and_types(tmp_path):
    """Demo seeds 7 positions: 4 stocks (1 with qty None), 1 crypto, 1 real estate, 1 savings."""
    from main import DEMO_POSITIONS, seed_demo_positions

    db_path = tmp_path / "demo.db"
    ctx = build_context(
        db_path=db_path, config_path=tmp_path / "config.toml", demo_mode=True, provider_name="mock"
    )
    seed_demo_positions(db_path)

    positions = ctx.portfolio_repo.list()
    assert len(positions) == 7

    stocks = [p for p in positions if p.asset_type == AssetType.STOCK]
    assert len(stocks) == 4
    qty_none = [p for p in stocks if p.quantity is None]
    assert len(qty_none) == 1
