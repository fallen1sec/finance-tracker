"""Tests for 6e-2: edit and delete holding submit callbacks and shared helper."""

import asyncio
import logging
from decimal import Decimal
from pathlib import Path

import pytest

from main import (
    make_add_holding_submit,
    make_edit_holding_submit,
    make_delete_holding_submit,
    _run_holding_action,
)
from src.app_context import build_context
from src.errors import ProviderError, StorageError
from src.models import AssetPosition, AssetType, Quote
from src.services.holding_service import HoldingEdit, HoldingValidationError

CANARY = "QQZX7"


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


# ---- shared helper _run_holding_action


def test_run_holding_action_validation_error_returns_code():
    def failing():
        raise HoldingValidationError("quantity_invalid")

    result = asyncio.run(_run_holding_action(failing))
    assert result == "quantity_invalid"


def test_run_holding_action_storage_error_returns_save_failed():
    def failing():
        raise StorageError("db error")

    result = asyncio.run(_run_holding_action(failing))
    assert result == "save_failed"


def test_run_holding_action_other_exception_returns_unexpected_and_logs_type(caplog):
    def failing():
        raise RuntimeError("boom")

    with caplog.at_level(logging.ERROR, logger="main"):
        result = asyncio.run(_run_holding_action(failing, action="test action"))
    assert result == "unexpected_error"
    messages = [r.getMessage() for r in caplog.records if r.name == "main"]
    assert messages == ["test action failed: RuntimeError"]


def test_run_holding_action_success_returns_none():
    def success():
        return "ignored"

    result = asyncio.run(_run_holding_action(success))
    assert result is None


# ---- make_add_holding_submit still behaves as before (regression)


def test_add_submit_success_returns_none_and_stores_row(tmp_path):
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
def test_add_submit_returns_validation_codes_and_saves_nothing(tmp_path, overrides, code):
    provider = FakeProvider()
    ctx = _ctx(tmp_path, provider)
    assert asyncio.run(make_add_holding_submit(ctx)(**_form(**overrides))) == code
    assert ctx.portfolio_repo.list() == []
    assert provider.calls == []


def test_add_submit_duplicate_returns_duplicate_code(tmp_path):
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


def test_add_submit_provider_error_returns_price_check_failed(tmp_path):
    ctx = _ctx(tmp_path, FakeProvider(error=ProviderError("failed to fetch quote")))
    assert asyncio.run(make_add_holding_submit(ctx)(**_form())) == "price_check_failed"
    assert ctx.portfolio_repo.list() == []


def test_add_submit_runtime_error_returns_unexpected_and_logs_type_only(tmp_path, caplog):
    ctx = _ctx(tmp_path, FakeProvider(error=RuntimeError(f"bug touching {CANARY}")))
    with caplog.at_level(logging.ERROR, logger="main"):
        result = asyncio.run(make_add_holding_submit(ctx)(**_form()))
    assert result == "unexpected_error"
    messages = [r.getMessage() for r in caplog.records if r.name == "main"]
    assert messages == ["add holding failed: RuntimeError"]
    assert CANARY not in " ".join(messages)
    assert ctx.portfolio_repo.list() == []


def test_add_submit_storage_error_returns_save_failed(tmp_path, monkeypatch):
    ctx = _ctx(tmp_path, FakeProvider(quotes={f"{CANARY}.NS": Quote(symbol="x", price=Decimal("5"))}))

    def boom(position):
        raise StorageError("db rejected the row")

    monkeypatch.setattr(ctx.portfolio_repo, "add", boom)
    assert asyncio.run(make_add_holding_submit(ctx)(**_form())) == "save_failed"
    assert ctx.portfolio_repo.get(f"{CANARY}.NS") is None


# ---- make_edit_holding_submit


def _add_stock(ctx, symbol, invested="5000.00", quantity="10", name="Test"):
    ctx.portfolio_repo.save(
        AssetPosition(
            id=symbol,
            asset_type=AssetType.STOCK,
            name=name,
            invested_amount=Decimal(invested),
            quantity=Decimal(quantity) if quantity is not None else None,
        )
    )


def _add_crypto(ctx, symbol, invested="5000.00", quantity="10", name="Test"):
    ctx.portfolio_repo.save(
        AssetPosition(
            id=symbol,
            asset_type=AssetType.CRYPTO,
            name=name,
            invested_amount=Decimal(invested),
            quantity=Decimal(quantity) if quantity is not None else None,
        )
    )


def _add_real_estate(ctx, symbol="RE-001", invested="50000.00", name="Apartment"):
    ctx.portfolio_repo.save(
        AssetPosition(
            id=symbol,
            asset_type=AssetType.REAL_ESTATE,
            name=name,
            invested_amount=Decimal(invested),
            current_value=Decimal("75000.00"),
        )
    )


def _add_savings(ctx, symbol="SAV-001", invested="30000.00", name="Emergency"):
    ctx.portfolio_repo.save(
        AssetPosition(
            id=symbol,
            asset_type=AssetType.SAVINGS,
            name=name,
            invested_amount=Decimal(invested),
            current_value=Decimal(invested),
        )
    )


def test_edit_submit_success_returns_none_and_row_changed(tmp_path):
    ctx = _ctx(tmp_path, FakeProvider())
    _add_stock(ctx, "EDITME.NS", invested="1000.00", quantity="10", name="Original")
    result = asyncio.run(make_edit_holding_submit(ctx)("EDITME.NS", "25", "2500.00", "Updated"))
    assert result is None
    pos = ctx.portfolio_repo.get("EDITME.NS")
    assert pos.quantity == Decimal("25")
    assert pos.invested_amount == Decimal("2500.00")
    assert pos.name == "Updated"
    assert pos.id == "EDITME.NS"
    assert pos.asset_type == AssetType.STOCK


@pytest.mark.parametrize(
    "bad_qty,code",
    [
        ("", "quantity_invalid"),
        ("0", "quantity_invalid"),
        ("-1", "quantity_invalid"),
        ("NaN", "quantity_invalid"),
        ("Infinity", "quantity_invalid"),
        ("1e3", "quantity_invalid"),
        ("1E-3", "quantity_invalid"),
        ("0.123456789", "quantity_invalid"),
    ],
)
def test_edit_submit_invalid_quantity_returns_code_row_unchanged(tmp_path, bad_qty, code):
    ctx = _ctx(tmp_path, FakeProvider())
    _add_stock(ctx, "QTYBAD.NS", invested="1000.00", quantity="10")
    result = asyncio.run(make_edit_holding_submit(ctx)("QTYBAD.NS", bad_qty, "1000.00", "x"))
    assert result == code
    assert ctx.portfolio_repo.get("QTYBAD.NS").quantity == Decimal("10")


@pytest.mark.parametrize(
    "bad_inv,code",
    [
        ("", "invested_invalid"),
        ("0", "invested_invalid"),
        ("-5", "invested_invalid"),
        ("100.005", "invested_invalid"),
        ("1e5", "invested_invalid"),
        ("99999999999", "invested_invalid"),
        ("NaN", "invested_invalid"),
        ("Infinity", "invested_invalid"),
    ],
)
def test_edit_submit_invalid_invested_returns_code_row_unchanged(tmp_path, bad_inv, code):
    ctx = _ctx(tmp_path, FakeProvider())
    _add_stock(ctx, "INVBAD.NS", invested="1000.00", quantity="10")
    result = asyncio.run(make_edit_holding_submit(ctx)("INVBAD.NS", "10", bad_inv, "x"))
    assert result == code
    assert ctx.portfolio_repo.get("INVBAD.NS").invested_amount == Decimal("1000.00")


def test_edit_submit_name_over_60_chars_returns_code_row_unchanged(tmp_path):
    ctx = _ctx(tmp_path, FakeProvider())
    _add_stock(ctx, "NAMLONG.NS", invested="1000.00", quantity="10", name="Original")
    result = asyncio.run(make_edit_holding_submit(ctx)("NAMLONG.NS", "10", "1000.00", "N" * 61))
    assert result == "name_too_long"
    assert ctx.portfolio_repo.get("NAMLONG.NS").name == "Original"


def test_edit_submit_empty_name_falls_back_to_symbol(tmp_path):
    ctx = _ctx(tmp_path, FakeProvider())
    _add_stock(ctx, "NAMFALL.NS", invested="1000.00", quantity="10")
    result = asyncio.run(make_edit_holding_submit(ctx)("NAMFALL.NS", "10", "1000.00", "   "))
    assert result is None
    assert ctx.portfolio_repo.get("NAMFALL.NS").name == "NAMFALL.NS"


def test_edit_submit_not_found_returns_not_found(tmp_path):
    ctx = _ctx(tmp_path, FakeProvider())
    result = asyncio.run(make_edit_holding_submit(ctx)("MISSING.NS", "1", "100.00", "x"))
    assert result == "not_found"


def test_edit_submit_real_estate_returns_not_editable_unchanged(tmp_path):
    ctx = _ctx(tmp_path, FakeProvider())
    _add_real_estate(ctx, "RE-001")
    result = asyncio.run(make_edit_holding_submit(ctx)("RE-001", "1", "100.00", "x"))
    assert result == "not_editable"
    assert ctx.portfolio_repo.get("RE-001").name == "Apartment"


def test_edit_submit_savings_returns_not_editable_unchanged(tmp_path):
    ctx = _ctx(tmp_path, FakeProvider())
    _add_savings(ctx, "SAV-001")
    result = asyncio.run(make_edit_holding_submit(ctx)("SAV-001", "1", "100.00", "x"))
    assert result == "not_editable"
    assert ctx.portfolio_repo.get("SAV-001").name == "Emergency"


def test_edit_submit_runtime_error_returns_unexpected_logs_type_only(tmp_path, caplog, monkeypatch):
    ctx = _ctx(tmp_path, FakeProvider())
    _add_stock(ctx, f"{CANARY}.NS", invested="1000.00", quantity="10")

    def boom(position_id, edit, repo):
        raise RuntimeError(f"bug touching {CANARY}")

    import main
    monkeypatch.setattr(main, "update_holding", boom)
    with caplog.at_level(logging.ERROR, logger="main"):
        result = asyncio.run(make_edit_holding_submit(ctx)(f"{CANARY}.NS", "5", "1000.00", "x"))
    assert result == "unexpected_error"
    messages = [r.getMessage() for r in caplog.records if r.name == "main"]
    assert messages == ["edit holding failed: RuntimeError"]
    assert CANARY not in " ".join(messages)


# ---- make_delete_holding_submit


def test_delete_submit_success_removes_row(tmp_path):
    ctx = _ctx(tmp_path, FakeProvider())
    _add_stock(ctx, "DELME.NS", invested="1000.00", quantity="10")
    assert ctx.portfolio_repo.get("DELME.NS") is not None
    result = asyncio.run(make_delete_holding_submit(ctx)("DELME.NS"))
    assert result is None
    assert ctx.portfolio_repo.get("DELME.NS") is None


def test_delete_submit_twice_returns_not_found(tmp_path):
    ctx = _ctx(tmp_path, FakeProvider())
    _add_stock(ctx, "DEL2.NS", invested="1000.00", quantity="10")
    asyncio.run(make_delete_holding_submit(ctx)("DEL2.NS"))
    result = asyncio.run(make_delete_holding_submit(ctx)("DEL2.NS"))
    assert result == "not_found"


def test_delete_submit_one_leaves_others(tmp_path):
    ctx = _ctx(tmp_path, FakeProvider())
    _add_stock(ctx, "KEEP1.NS", invested="1000.00", quantity="10")
    _add_stock(ctx, "KEEP2.NS", invested="2000.00", quantity="20")
    asyncio.run(make_delete_holding_submit(ctx)("KEEP1.NS"))
    assert ctx.portfolio_repo.get("KEEP1.NS") is None
    assert ctx.portfolio_repo.get("KEEP2.NS") is not None
    assert ctx.portfolio_repo.get("KEEP2.NS").quantity == Decimal("20")


def test_delete_submit_no_symbol_leak(tmp_path, caplog):
    canary = "QQZX7"
    symbol = f"{canary}.NS"
    ctx = _ctx(tmp_path, FakeProvider())
    _add_stock(ctx, symbol, invested="1000.00", quantity="10")
    caplog.set_level(logging.DEBUG)
    asyncio.run(make_delete_holding_submit(ctx)(symbol))
    with caplog.at_level(logging.ERROR, logger="main"):
        result = asyncio.run(make_delete_holding_submit(ctx)(symbol))
    assert result == "not_found"
    messages = [r.getMessage() for r in caplog.records if r.name == "main"]
    assert canary not in " ".join(messages)