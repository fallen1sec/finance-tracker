"""Tests for holding_service: parse_holding validation and add_holding (6b)."""

from decimal import Decimal
from pathlib import Path

import pytest

from src.errors import StorageError
from src.models import AssetPosition, AssetType
from src.services.holding_service import (
    HoldingInput,
    HoldingValidationError,
    add_holding,
    parse_holding,
)
from src.storage import db
from src.storage.repositories import PortfolioRepo
from src.ui.formatting import holding_error_text

# Distinctive symbol: if it ever leaks into an error message, the asserts catch it.
LEAK_CANARY = "QQZX7"


def _raw(symbol="RELIANCE.NS", quantity="10", invested="11500.00", name="Reliance Industries"):
    return HoldingInput(symbol=symbol, quantity=quantity, invested=invested, name=name)


def _expect(code, **overrides):
    with pytest.raises(HoldingValidationError) as excinfo:
        parse_holding(_raw(**overrides))
    assert excinfo.value.message == code
    return excinfo.value


# ---- valid inputs


def test_valid_stock_builds_expected_position():
    pos = parse_holding(_raw(name=""))
    assert pos == AssetPosition(
        id="RELIANCE.NS",
        asset_type=AssetType.STOCK,
        name="RELIANCE.NS",
        invested_amount=Decimal("11500.00"),
        quantity=Decimal("10"),
    )
    assert pos.asset_type is AssetType.STOCK


def test_valid_crypto_btc_inr():
    pos = parse_holding(_raw(symbol="BTC-INR", quantity="0.01", invested="46000.00"))
    assert pos.id == "BTC-INR"
    assert pos.asset_type is AssetType.CRYPTO
    assert pos.quantity == Decimal("0.01")
    assert pos.invested_amount == Decimal("46000.00")


def test_lowercase_and_padded_symbol_is_normalized():
    pos = parse_holding(_raw(symbol="  tcs.ns ", name="  Tata Consultancy  "))
    assert pos.id == "TCS.NS"
    assert pos.name == "Tata Consultancy"


@pytest.mark.parametrize("quantity", ["0.00000001", "10", "0.5"])
def test_valid_quantities(quantity):
    assert parse_holding(_raw(quantity=quantity)).quantity == Decimal(quantity)


@pytest.mark.parametrize("invested", ["100", "100.5", "100.50", "0.01"])
def test_valid_invested_amounts(invested):
    assert parse_holding(_raw(invested=invested)).invested_amount == Decimal(invested)


# ---- invalid symbols


@pytest.mark.parametrize(
    "symbol",
    [
        "",
        "   ",
        "INFY",
        ".NS",
        "-INR",
        "RELI ANCE.NS",
        "A" * 18 + ".NS",  # 21 characters
        "AAPL",
        "RELIANCE.NSE",
        "TCS_NS",  # underscore not allowed
        "INFY.NS!",
    ],
)
def test_invalid_symbols(symbol):
    _expect("symbol_invalid", symbol=symbol)


# ---- invalid quantities


@pytest.mark.parametrize(
    "quantity", ["", "  ", "abc", "0", "-1", "NaN", "Infinity", "1e3", "1E-3", "0.123456789"]
)
def test_invalid_quantities(quantity):
    _expect("quantity_invalid", quantity=quantity)


# ---- invalid invested amounts


@pytest.mark.parametrize(
    "invested", ["", "0", "-5", "100.005", "1e5", "99999999999", "NaN", "Infinity"]
)
def test_invalid_invested(invested):
    _expect("invested_invalid", invested=invested)


# ---- name rules


def test_empty_name_falls_back_to_symbol():
    pos = parse_holding(_raw(name="   "))
    assert pos.name == "RELIANCE.NS"


def test_name_over_60_chars_rejected():
    _expect("name_too_long", name="N" * 61)
    # boundary: exactly 60 is fine
    assert parse_holding(_raw(name="N" * 60)).name == "N" * 60


# ---- no symbol leaks


def test_no_error_message_contains_typed_symbol():
    cases = [
        _raw(symbol=f"{LEAK_CANARY}.NS", quantity="0"),
        _raw(symbol=f"{LEAK_CANARY}.NS", invested="-5"),
        _raw(symbol=f"{LEAK_CANARY}", quantity="1"),
        _raw(symbol=f"{LEAK_CANARY}.NS", quantity="1", invested="100.005"),
        _raw(symbol=f"{LEAK_CANARY}.NS", invested="1", name=f"{LEAK_CANARY} " + "x" * 60),
    ]
    for raw in cases:
        with pytest.raises(HoldingValidationError) as excinfo:
            parse_holding(raw)
        assert LEAK_CANARY not in str(excinfo.value)
        assert LEAK_CANARY not in excinfo.value.message


# ---- add_holding against a temp DB


def _open_repo(tmp_path) -> PortfolioRepo:
    db_path = tmp_path / "finance_tracker.db"
    db.open_database(db_path, backup=False)
    return PortfolioRepo(db_path)


def test_add_holding_stores_retrievable_row(tmp_path):
    repo = _open_repo(tmp_path)
    position = add_holding(_raw(symbol="HDFCBANK.NS"), repo)
    loaded = repo.get("HDFCBANK.NS")
    assert loaded == position
    assert loaded.quantity == Decimal("10")


def test_add_holding_duplicate_raises_storage_error_row_unchanged(tmp_path):
    repo = _open_repo(tmp_path)
    first = add_holding(_raw(symbol="WIPRO.NS", invested="2000.00"), repo)
    with pytest.raises(StorageError) as excinfo:
        add_holding(_raw(symbol="WIPRO.NS", invested="1.00", name="Hijack"), repo)
    assert repo.get("WIPRO.NS") == first
    assert "WIPRO" not in str(excinfo.value)


# ---- display wording mapping lives in ui/

SERVICE_FILE = Path(__file__).resolve().parents[1] / "src" / "services" / "holding_service.py"


def test_holding_error_text_covers_all_codes_and_fallback():
    assert holding_error_text("symbol_invalid") == "Symbol must end in .NS, .BO or -INR"
    assert (
        holding_error_text("quantity_invalid")
        == "Quantity must be a positive number with at most 8 decimals"
    )
    assert (
        holding_error_text("invested_invalid")
        == "Amount must be greater than zero with at most 2 decimals"
    )
    assert holding_error_text("name_too_long") == "Name is too long (60 characters max)"
    assert holding_error_text("duplicate") == "You already hold this symbol. Edit it instead"
    generic = holding_error_text("some_unknown_code")
    assert generic == "That entry could not be saved. Please check the values."
    # Display wording must not live in the service module.
    assert "Symbol must end" not in SERVICE_FILE.read_text(encoding="utf-8")


# ---- architecture check on the service module


def test_holding_service_imports_stay_clean():
    source = SERVICE_FILE.read_text(encoding="utf-8")
    for forbidden in ("import flet", "yfinance", "sqlite3", "src.ui"):
        assert forbidden not in source
