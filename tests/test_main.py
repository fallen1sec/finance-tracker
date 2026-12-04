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

    def add(self, *controls):
        self.controls.extend(controls)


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


def _all_text(page) -> str:
    """Extract all text values from a page's control tree."""
    out = []

    def collect(control):
        if hasattr(control, "value") and isinstance(control.value, str):
            out.append(control.value)
        for child in getattr(control, "controls", None) or []:
            collect(child)
        content = getattr(control, "content", None)
        if content is not None and not isinstance(content, str):
            collect(content)

    for c in page.controls:
        collect(c)
    return " ".join(out)


def test_build_page_config_error_shows_warning(tmp_path):
    """6d-1: build_page with config_error shows warning and does not raise."""
    ctx = build_context(
        db_path=tmp_path / "finance_tracker.db",
        config_path=tmp_path / "config.toml",
        provider_name="mock",
    )
    ctx.config_error = "invalid TOML syntax at line 5"
    page = _RecordingPage()
    asyncio.run(build_page(page, ctx, demo_mode=True, mock_mode=True))
    # Warning text should be present in page controls
    text_content = _all_text(page)
    assert "invalid TOML syntax at line 5" in text_content
    assert "Using default settings. Your config file was left unchanged." in text_content


def test_load_dashboard_config_error_persists_after_reload(tmp_path):
    """6d-1: config error warning stays visible after a second load_dashboard call."""
    from main import load_dashboard

    ctx = build_context(
        db_path=tmp_path / "finance_tracker.db",
        config_path=tmp_path / "config.toml",
        provider_name="mock",
    )
    ctx.config_error = "bad value for key 'x'"
    page = _RecordingPage()
    asyncio.run(load_dashboard(page, ctx, demo_mode=True, mock_mode=True))
    asyncio.run(load_dashboard(page, ctx, demo_mode=True, mock_mode=True))
    text_content = _all_text(page)
    assert "bad value for key 'x'" in text_content
    assert "Using default settings. Your config file was left unchanged." in text_content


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
