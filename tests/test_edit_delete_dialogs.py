"""Tests for 6e-2: edit-holding and delete-holding dialogs."""

import asyncio
from pathlib import Path

import flet as ft
import pytest

from src.ui.edit_holding_dialog import build_edit_holding_dialog
from src.ui.delete_holding_dialog import build_delete_holding_dialog
from src.ui.formatting import holding_error_text

# Architecture check paths
EDIT_DIALOG_FILE = Path(__file__).resolve().parents[1] / "src" / "ui" / "edit_holding_dialog.py"
DELETE_DIALOG_FILE = Path(__file__).resolve().parents[1] / "src" / "ui" / "delete_holding_dialog.py"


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


# ---- edit-holding dialog


def test_edit_dialog_constructs_real_controls():
    async def unused_submit(*a):
        return None

    async def unused_saved():
        return None

    dialog = build_edit_holding_dialog(
        symbol_text="TEST.NS",
        quantity="10",
        invested="5000.00",
        name="Test Holding",
        submit=unused_submit,
        on_saved=unused_saved,
    )
    assert isinstance(dialog, ft.AlertDialog)
    assert dialog.title.value == "Edit holding"
    # Symbol text, quantity, invested, name, error_text = 5 controls
    # (no status_text like add dialog)
    fields = [c for c in dialog.content.controls if isinstance(c, ft.TextField)]
    assert len(fields) == 3  # quantity, invested, name
    assert len(dialog.actions) == 2
    assert isinstance(dialog.actions[0], ft.Button)  # Cancel
    assert isinstance(dialog.actions[1], ft.Button)  # Save


def test_edit_dialog_prefilled_values():
    async def unused_submit(*a):
        return None

    async def unused_saved():
        return None

    dialog = build_edit_holding_dialog(
        symbol_text="TEST.NS",
        quantity="25",
        invested="12345.67",
        name="My Holding",
        submit=unused_submit,
        on_saved=unused_saved,
    )
    fields = [c for c in dialog.content.controls if isinstance(c, ft.TextField)]
    # Order: quantity, invested, name
    assert fields[0].value == "25"
    assert fields[1].value == "12345.67"
    assert fields[2].value == "My Holding"
    # Symbol text is shown as a Text control, not a field
    text_controls = [c for c in dialog.content.controls if isinstance(c, ft.Text)]
    symbol_texts = [t for t in text_controls if "TEST.NS" in t.value]
    assert len(symbol_texts) == 1


def test_edit_dialog_quantity_none_gives_empty_field():
    async def unused_submit(*a):
        return None

    async def unused_saved():
        return None

    dialog = build_edit_holding_dialog(
        symbol_text="TEST.NS",
        quantity="",  # empty string for None
        invested="5000.00",
        name="Test",
        submit=unused_submit,
        on_saved=unused_saved,
    )
    fields = [c for c in dialog.content.controls if isinstance(c, ft.TextField)]
    assert fields[0].value == ""


def test_edit_dialog_second_click_while_running_ignored():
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
        dialog = build_edit_holding_dialog(
            symbol_text="TEST.NS",
            quantity="10",
            invested="5000.00",
            name="Test",
            submit=slow_submit,
            on_saved=on_saved,
        )
        save = dialog.actions[1]
        # No status_text in edit dialog, so we check disabled state
        first = asyncio.create_task(save.on_click(None))
        await started.wait()
        assert save.disabled is True
        await save.on_click(None)  # ignored while the first is running
        assert len(calls) == 1
        release.set()
        await first
        assert save.disabled is False
        assert saved == [True]

    asyncio.run(scenario())


def test_edit_dialog_error_code_shows_wording_keeps_values():
    async def failing_submit(*args):
        return "quantity_invalid"

    async def on_saved():
        raise AssertionError("on_saved must not run on error")

    async def scenario():
        dialog = build_edit_holding_dialog(
            symbol_text="TEST.NS",
            quantity="10",
            invested="5000.00",
            name="Test",
            submit=failing_submit,
            on_saved=on_saved,
        )
        fields = [c for c in dialog.content.controls if isinstance(c, ft.TextField)]
        fields[0].value = "BADQTY"
        await dialog.actions[1].on_click(None)
        # Error text is the last control in content (after the 3 fields)
        error_text = dialog.content.controls[-1]
        assert error_text.value == holding_error_text("quantity_invalid")
        assert fields[0].value == "BADQTY"  # typed values kept
        assert dialog.actions[1].disabled is False  # restored via finally

    asyncio.run(scenario())


# ---- delete-holding dialog


def test_delete_dialog_constructs_real_controls():
    async def unused_submit():
        return None

    async def unused_done():
        return None

    dialog = build_delete_holding_dialog(
        position_id="TEST.NS",
        display_name="Test Holding",
        submit=unused_submit,
        on_done=unused_done,
    )
    assert isinstance(dialog, ft.AlertDialog)
    assert dialog.title.value == "Delete holding"
    assert len(dialog.actions) == 2
    assert isinstance(dialog.actions[0], ft.Button)  # Cancel
    assert isinstance(dialog.actions[1], ft.Button)  # Delete
    assert dialog.actions[1].color == ft.Colors.RED
    # Check confirmation text is shown
    texts = _collected_strings(dialog.content)
    joined = " ".join(texts)
    assert "Test Holding" in joined
    assert "This removes the holding from your portfolio" in joined
    assert "Past daily snapshots are not changed" in joined


def test_delete_dialog_cancel_does_not_call_submit():
    submit_called = []

    async def submit(position_id):
        submit_called.append(position_id)
        return None

    async def on_done():
        raise AssertionError("on_done must not run on cancel")

    async def scenario():
        dialog = build_delete_holding_dialog(
            position_id="TEST.NS",
            display_name="Test Holding",
            submit=submit,
            on_done=on_done,
        )
        cancel = dialog.actions[0]
        # on_cancel is not async
        cancel.on_click(None)
        # Dialog should be closed
        assert dialog.open is False
        # But submit should not have been called
        assert submit_called == []

    asyncio.run(scenario())


def test_delete_dialog_error_keeps_dialog_open():
    async def failing_submit(position_id):
        return "not_found"

    async def on_done():
        raise AssertionError("on_done must not run on error")

    async def scenario():
        dialog = build_delete_holding_dialog(
            position_id="TEST.NS",
            display_name="Test Holding",
            submit=failing_submit,
            on_done=on_done,
        )
        delete = dialog.actions[1]
        await delete.on_click(None)
        # Error text should be visible
        error_text = dialog.content.controls[-1]
        assert error_text.value == holding_error_text("not_found")
        # Delete button should be re-enabled (not left disabled)
        assert delete.disabled is False
        # on_done should not have been called (dialog not closed)

    asyncio.run(scenario())


def test_delete_dialog_success_calls_on_done_once():
    on_done_calls = []

    async def submit(position_id):
        return None

    async def on_done():
        on_done_calls.append(True)

    async def scenario():
        dialog = build_delete_holding_dialog(
            position_id="TEST.NS",
            display_name="Test Holding",
            submit=submit,
            on_done=on_done,
        )
        delete = dialog.actions[1]
        await delete.on_click(None)
        assert on_done_calls == [True]
        assert dialog.open is False

    asyncio.run(scenario())


def test_delete_dialog_second_click_while_running_ignored():
    started = asyncio.Event()
    release = asyncio.Event()
    calls = []
    done_called = []

    async def slow_submit(position_id):
        calls.append(position_id)
        started.set()
        await release.wait()
        return None

    async def on_done():
        done_called.append(True)

    async def scenario():
        dialog = build_delete_holding_dialog(
            position_id="TEST.NS",
            display_name="Test Holding",
            submit=slow_submit,
            on_done=on_done,
        )
        delete = dialog.actions[1]
        status_text = dialog.content.controls[1]  # warning, status, error
        first = asyncio.create_task(delete.on_click(None))
        await started.wait()
        assert delete.disabled is True
        assert status_text.visible is True
        await delete.on_click(None)  # ignored while the first is running
        assert len(calls) == 1
        release.set()
        await first
        assert delete.disabled is False
        assert status_text.visible is False
        assert done_called == [True]

    asyncio.run(scenario())


# ---- architecture


def test_edit_holding_dialog_imports_stay_clean():
    source = EDIT_DIALOG_FILE.read_text(encoding="utf-8")
    for forbidden in ("src.services", "src.storage", "src.providers", "yfinance", "sqlite3"):
        assert forbidden not in source


def test_delete_holding_dialog_imports_stay_clean():
    source = DELETE_DIALOG_FILE.read_text(encoding="utf-8")
    for forbidden in ("src.services", "src.storage", "src.providers", "yfinance", "sqlite3"):
        assert forbidden not in source