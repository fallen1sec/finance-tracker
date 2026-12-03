"""Regression tests for main.py startup."""

import asyncio
import inspect
import logging

from main import _page, build_page
from src.app_context import build_context
from src.storage import db


class _FakePage:
    """A page whose run_task mirrors Flet 1.1.2's coroutine-function check."""

    def run_task(self, handler, *args, **kwargs):
        if not inspect.iscoroutinefunction(handler):
            raise TypeError("handler must be a coroutine function")


def test_run_task_receives_coroutine_function_not_lambda():
    """_page must pass build_page directly so run_task does not raise TypeError."""
    page = _FakePage()
    # ctx is unused by the fake run_task
    _page(page, None)


class _RecordingPage(_FakePage):
    """A page stand-in good enough for build_page's render path."""

    def __init__(self):
        self.controls = []
        self.banner = None

    def add(self, *controls):
        self.controls.extend(controls)

    def open(self, control):
        pass


class _EmptyPortfolioRepo:
    def list(self):
        return []


class _GuardedCtx:
    """Context whose snapshot_repo access always explodes."""

    def __init__(self):
        self.config_error = None
        self.portfolio_repo = _EmptyPortfolioRepo()
        self.provider = None
        self.cache = None

    @property
    def snapshot_repo(self):
        raise AssertionError("snapshot code must not run in demo or mock mode")


def test_build_page_demo_mode_never_touches_snapshot_repo():
    """Demo mode must not even look at ctx.snapshot_repo."""
    ctx = _GuardedCtx()
    asyncio.run(build_page(_RecordingPage(), ctx, demo_mode=True, mock_mode=False))


def test_build_page_mock_mode_never_touches_snapshot_repo():
    """Mock provider runs must not even look at ctx.snapshot_repo."""
    ctx = _GuardedCtx()
    asyncio.run(build_page(_RecordingPage(), ctx, demo_mode=False, mock_mode=True))


def test_load_dashboard_can_run_twice_without_duplicating(tmp_path):
    """6d: load_dashboard clears the page, so a re-run replaces, never appends."""
    from main import load_dashboard

    ctx = build_context(
        db_path=tmp_path / "finance_tracker.db",
        config_path=tmp_path / "config.toml",
        provider_name="mock",
    )
    page = _RecordingPage()
    asyncio.run(load_dashboard(page, ctx, demo_mode=True, mock_mode=True))
    first_count = len(page.controls)
    asyncio.run(load_dashboard(page, ctx, demo_mode=True, mock_mode=True))
    assert len(page.controls) == first_count
    assert first_count == 1


def test_build_page_real_mode_records_snapshot(tmp_path, caplog):
    """Non-demo, non-mock runs call record_daily_snapshot (empty views skip)."""
    ctx = build_context(
        db_path=tmp_path / "finance_tracker.db",
        config_path=tmp_path / "config.toml",
        provider_name="yahoo",
    )
    with caplog.at_level(logging.INFO, logger="src.services.snapshot_service"):
        asyncio.run(build_page(_RecordingPage(), ctx, demo_mode=False, mock_mode=False))
    messages = [
        r.getMessage()
        for r in caplog.records
        if r.name == "src.services.snapshot_service"
    ]
    assert messages == ["daily snapshot: skipped_no_positions"]
    conn = db.get_connection(tmp_path / "finance_tracker.db")
    try:
        assert conn.execute("SELECT COUNT(*) FROM snapshots").fetchone()[0] == 0
    finally:
        conn.close()
