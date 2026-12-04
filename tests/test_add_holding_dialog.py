"""Tests for 6d: add-holding submit callback, dialog locking, dashboard button."""

import asyncio
import logging
from decimal import Decimal
from pathlib import Path

import flet as ft
import pytest

from main import make_add_holding_submit
from src.app_context import build_context
from src.errors import ProviderError, StorageError
from src.models import AssetPosition, AssetType, Quote
from src.ui.add_holding_dialog import build_add_holding_dialog
from src.ui.dashboard import build_dashboard
from src.ui.formatting import holding_error_text

CANARY = "QQZX7"
DIALOG_FILE = Path(__file__).resolve().parents[1] / "src" / "ui" / "add_holding_dialog.py"


class FakeProvider:
    def __init__(self, quotes=None, error=None):
        self.quotes = quotes if quotes is not None else {}
        self.error = error
        self.calls = []

    def get_quotes(self, symbols):
        self.calls.append(list(symbols))
        if self.error is not None:
            raise self.error
        return dict(self.quotes)


def _ctx(tmp_path, provider):
    ctx = build_context(
        db_path=tmp_path / "app.db",
        config_path=tmp_path / "config.toml",
        provider_name="mock",
    )
    ctx.provider = provider
    return ctx


def _form(**overrides):
    base = {"symbol": f"{CANARY}.NS", "quantity": "10", "invested": "5000.00", "name": ""}
    base.update(overrides)
    return base


# ---- submit callback


def test_submit_success_returns_none_and_stores_row(tmp_path):
    provider = FakeProvider(quotes={f"{CANARY}.NS": Quote(symbol="x", price=Decimal("123.45"))})
    ctx = _ctx(tmp_path, provider)
    assert asyncio.run(make_add_holding_submit(ctx)(**_form())) is None
    assert ctx.portfolio_repo.get(f"{CANARY}.NS") is not None
    assert provider.calls == [[f"{CANARY}.NS"]]


@pytest.mark.parametrize(
    "overrides,code",
    [
        ({"symbol": "AAPL"}, "symbol_invalid"),
        ({"quantity": "0"}, "quantity_invalid"),
        ({"invested": "-5"}, "invested_invalid"),
        ({"name": "x" * 61}, "name_too_long"),
    ],
)
def test_submit_returns_validation_codes_and_saves_nothing(tmp_path, overrides, code):
    provider = FakeProvider()
    ctx = _ctx(tmp_path, provider)
    assert asyncio.run(make_add_holding_submit(ctx)(**_form(**overrides))) == code
    assert ctx.portfolio_repo.list() == []
    assert provider.calls == []  # invalid input never reaches the provider


def test_submit_duplicate_returns_duplicate_code(tmp_path):
    ctx = _ctx(tmp_path, FakeProvider())
    ctx.portfolio_repo.save(
        AssetPosition(
            id=f"{CANARY}.NS",
            asset_type=AssetType.STOCK,
            name="Original",
            invested_amount=Decimal("100.00"),
            quantity=Decimal("1"),
        )
    )
    assert asyncio.run(make_add_holding_submit(ctx)(**_form(invested="9999.00"))) == "duplicate"
    assert ctx.portfolio_repo.get(f"{CANARY}.NS").name == "Original"


def test_submit_provider_error_returns_price_check_failed(tmp_path):
    ctx = _ctx(tmp_path, FakeProvider(error=ProviderError("failed to fetch quote")))
    assert asyncio.run(make_add_holding_submit(ctx)(**_form())) == "price_check_failed"
    assert ctx.portfolio_repo.list() == []


def test_submit_runtime_error_returns_unexpected_and_logs_type_only(tmp_path, caplog):
    ctx = _ctx(tmp_path, FakeProvider(error=RuntimeError(f"bug touching {CANARY}")))
    with caplog.at_level(logging.ERROR, logger="main"):
        result = asyncio.run(make_add_holding_submit(ctx)(**_form()))
    assert result == "unexpected_error"
    messages = [r.getMessage() for r in caplog.records if r.name == "main"]
    assert messages == ["add holding failed: RuntimeError"]
    assert CANARY not in " ".join(messages)
    assert ctx.portfolio_repo.list() == []


def test_submit_storage_error_returns_save_failed(tmp_path, monkeypatch):
    ctx = _ctx(tmp_path, FakeProvider(quotes={f"{CANARY}.NS": Quote(symbol="x", price=Decimal("5"))}))

    def boom(position):
        raise StorageError("db rejected the row")

    monkeypatch.setattr(ctx.portfolio_repo, "add", boom)
    assert asyncio.run(make_add_holding_submit(ctx)(**_form())) == "save_failed"
    assert ctx.portfolio_repo.get(f"{CANARY}.NS") is None


# ---- dialog construction and submit lock


def _collected_strings(control) -> list:
    found = []
    for attr in ("value", "content"):
        v = getattr(control, attr, None)
        if isinstance(v, str):
            found.append(v)
    inner = getattr(control, "content", None)
    if inner is not None and not isinstance(inner, str):
        found.extend(_collected_strings(inner))
    for child in getattr(control, "controls", None) or []:
        found.extend(_collected_strings(child))
    return found


def test_dialog_constructs_real_controls():
    async def unused_submit(*a):
        return None

    async def unused_saved():
        return None

    dialog = build_add_holding_dialog(unused_submit, unused_saved)
    assert isinstance(dialog, ft.AlertDialog)
    fields = [c for c in dialog.content.controls if isinstance(c, ft.TextField)]
    assert len(fields) == 4
    assert len(dialog.actions) == 2
    assert isinstance(dialog.actions[0], ft.Button)  # Cancel
    assert isinstance(dialog.actions[1], ft.Button)  # Save


def test_second_click_while_running_is_ignored():
    started = asyncio.Event()
    release = asyncio.Event()
    calls = []
    saved = []

    async def slow_submit(*args):
        calls.append(args)
        started.set()
        await release.wait()
        return None

    async def on_saved():
        saved.append(True)

    async def scenario():
        dialog = build_add_holding_dialog(slow_submit, on_saved)
        save = dialog.actions[1]
        status_text = dialog.content.controls[4]
        first = asyncio.create_task(save.on_click(None))
        await started.wait()
        assert save.disabled is True
        assert status_text.visible is True
        await save.on_click(None)  # ignored while the first is running
        assert len(calls) == 1
        release.set()
        await first
        assert save.disabled is False
        assert status_text.visible is False
        assert saved == [True]

    asyncio.run(scenario())


def test_error_code_shows_wording_and_keeps_typed_values():
    async def failing_submit(*args):
        return "symbol_invalid"

    async def on_saved():
        raise AssertionError("on_saved must not run on error")

    async def scenario():
        dialog = build_add_holding_dialog(failing_submit, on_saved)
        fields = dialog.content.controls[:4]
        fields[0].value = "BADINPUT"
        await dialog.actions[1].on_click(None)
        error_text = dialog.content.controls[5]
        assert error_text.value == holding_error_text("symbol_invalid")
        assert fields[0].value == "BADINPUT"  # typed values kept
        assert dialog.actions[1].disabled is False  # restored via finally

    asyncio.run(scenario())


# ---- dashboard button


def test_dashboard_no_add_button_without_callback():
    control = build_dashboard([])
    assert "Add holding" not in _collected_strings(control)


def test_dashboard_add_button_with_callback():
    control = build_dashboard([], on_add_holding=lambda: None)
    assert "Add holding" in _collected_strings(control)


def test_load_dashboard_wiring_mock_hides_button_demo_shows_it(tmp_path):
    from main import load_dashboard
    from tests.test_main import _RecordingPage

    ctx = _ctx(tmp_path, FakeProvider())
    page = _RecordingPage()
    asyncio.run(load_dashboard(page, ctx, demo_mode=False, mock_mode=True))
    assert "Add holding" not in _collected_strings(page.controls[0])
    page2 = _RecordingPage()
    asyncio.run(load_dashboard(page2, ctx, demo_mode=True, mock_mode=False))
    assert "Add holding" in _collected_strings(page2.controls[0])


# ---- 6e-2: edit/delete callback wiring


def _all_text(page) -> str:
    """Extract all text values from a page's control tree."""
    out = []

    def collect(control):
        if hasattr(control, "value") and isinstance(control.value, str):
            out.append(control.value)
        if hasattr(control, "tooltip") and isinstance(control.tooltip, str):
            out.append(control.tooltip)
        for child in getattr(control, "controls", None) or []:
            collect(child)
        content = getattr(control, "content", None)
        if content is not None and not isinstance(content, str):
            collect(content)

    # page.controls might contain a single SafeArea that wraps everything
    for c in getattr(page, "controls", []) or []:
        collect(c)
    return " ".join(out)


def test_load_dashboard_wiring_mock_hides_edit_delete(tmp_path):
    from main import load_dashboard
    from tests.test_main import _RecordingPage

    ctx = _ctx(tmp_path, FakeProvider())
    # Add a stock position so buttons would appear
    from src.models import AssetPosition, AssetType
    from decimal import Decimal
    ctx.portfolio_repo.save(
        AssetPosition(
            id="TEST.NS",
            asset_type=AssetType.STOCK,
            name="Test",
            invested_amount=Decimal("1000.00"),
            quantity=Decimal("10"),
        )
    )
    page = _RecordingPage()
    asyncio.run(load_dashboard(page, ctx, demo_mode=False, mock_mode=True))
    # Mock mode: no edit/delete callbacks passed
    text = _all_text(page)
    assert "Edit this holding" not in text
    assert "Delete this holding" not in text


def test_load_dashboard_wiring_demo_shows_edit_delete(tmp_path):
    from main import load_dashboard
    from tests.test_main import _RecordingPage

    ctx = _ctx(tmp_path, FakeProvider())
    # Add a stock position so buttons would appear
    from src.models import AssetPosition, AssetType
    from decimal import Decimal
    ctx.portfolio_repo.save(
        AssetPosition(
            id="TEST.NS",
            asset_type=AssetType.STOCK,
            name="Test",
            invested_amount=Decimal("1000.00"),
            quantity=Decimal("10"),
        )
    )
    page = _RecordingPage()
    asyncio.run(load_dashboard(page, ctx, demo_mode=True, mock_mode=False))
    # Demo mode: edit/delete callbacks passed
    text = _all_text(page)
    assert "Edit this holding" in text
    assert "Delete this holding" in text


def test_load_dashboard_wiring_normal_shows_edit_delete(tmp_path):
    from main import load_dashboard
    from tests.test_main import _RecordingPage

    ctx = _ctx(tmp_path, FakeProvider())
    # Add a stock position so buttons would appear
    from src.models import AssetPosition, AssetType
    from decimal import Decimal
    ctx.portfolio_repo.save(
        AssetPosition(
            id="TEST.NS",
            asset_type=AssetType.STOCK,
            name="Test",
            invested_amount=Decimal("1000.00"),
            quantity=Decimal("10"),
        )
    )
    page = _RecordingPage()
    asyncio.run(load_dashboard(page, ctx, demo_mode=False, mock_mode=False))
    # Normal mode: edit/delete callbacks passed
    text = _all_text(page)
    assert "Edit this holding" in text
    assert "Delete this holding" in text


# ---- architecture


def test_add_holding_dialog_imports_stay_clean():
    source = DIALOG_FILE.read_text(encoding="utf-8")
    for forbidden in ("src.services", "src.storage", "src.providers", "yfinance", "sqlite3"):
        assert forbidden not in source
