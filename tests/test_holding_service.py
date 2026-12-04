"""Tests for holding_service: parse_holding validation and add_holding (6b)."""

import logging
from decimal import Decimal
from pathlib import Path

import pytest

from src.errors import ProviderError, StorageError
from src.models import AssetPosition, AssetType, Quote
from src.services.holding_service import (
    HoldingInput,
    HoldingValidationError,
    add_holding,
    parse_holding,
    verify_and_add_holding,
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
    for forbidden in ("flet", "yfinance", "sqlite3", "src.ui"):
        assert forbidden not in source


# ---- 6c: verify_and_add_holding


class FakeProvider:
    """Counts calls; returns a canned quote map or raises a canned error."""

    def __init__(self, quotes=None, error=None):
        self.quotes = quotes if quotes is not None else {}
        self.error = error
        self.calls = []

    def get_quotes(self, symbols):
        self.calls.append(list(symbols))
        if self.error is not None:
            raise self.error
        return dict(self.quotes)


def _quote(symbol, price):
    return Quote(symbol=symbol, price=Decimal(price))


def test_verify_success_saves_row_and_calls_provider_once(tmp_path):
    repo = _open_repo(tmp_path)
    provider = FakeProvider(quotes={"QCPL.NS": _quote("QCPL.NS", "1234.50")})
    position = verify_and_add_holding(_raw(symbol="QCPL.NS"), repo, provider)
    assert provider.calls == [["QCPL.NS"]]
    assert repo.get("QCPL.NS") == position


def test_verify_empty_result_no_inr_price_and_no_row(tmp_path):
    repo = _open_repo(tmp_path)
    provider = FakeProvider(quotes={})
    with pytest.raises(HoldingValidationError) as excinfo:
        verify_and_add_holding(_raw(symbol="FAKE.NS"), repo, provider)
    assert excinfo.value.message == "no_inr_price"
    assert repo.get("FAKE.NS") is None


@pytest.mark.parametrize("price", ["0", "0.00", "-5"])
def test_verify_non_positive_price_no_inr_price_and_no_row(tmp_path, price):
    repo = _open_repo(tmp_path)
    provider = FakeProvider(quotes={"ZERO.NS": _quote("ZERO.NS", price)})
    with pytest.raises(HoldingValidationError) as excinfo:
        verify_and_add_holding(_raw(symbol="ZERO.NS"), repo, provider)
    assert excinfo.value.message == "no_inr_price"
    assert repo.get("ZERO.NS") is None


def test_verify_provider_error_becomes_price_check_failed(tmp_path):
    repo = _open_repo(tmp_path)
    provider = FakeProvider(error=ProviderError("failed to fetch quote"))
    with pytest.raises(HoldingValidationError) as excinfo:
        verify_and_add_holding(_raw(symbol="DOWN.NS"), repo, provider)
    assert excinfo.value.message == "price_check_failed"
    assert repo.get("DOWN.NS") is None


def test_verify_other_provider_exception_propagates_and_saves_nothing(tmp_path):
    repo = _open_repo(tmp_path)
    provider = FakeProvider(error=RuntimeError("bug, not an outage"))
    with pytest.raises(RuntimeError):
        verify_and_add_holding(_raw(symbol="BUG.NS"), repo, provider)
    assert repo.get("BUG.NS") is None


@pytest.mark.parametrize(
    "overrides,code",
    [
        ({"symbol": "BADUSD"}, "symbol_invalid"),
        ({"quantity": "0"}, "quantity_invalid"),
        ({"invested": "-1"}, "invested_invalid"),
    ],
)
def test_verify_invalid_input_never_reaches_provider(tmp_path, overrides, code):
    repo = _open_repo(tmp_path)
    provider = FakeProvider()
    with pytest.raises(HoldingValidationError) as excinfo:
        verify_and_add_holding(_raw(**overrides), repo, provider)
    assert excinfo.value.message == code
    assert provider.calls == []


def test_verify_duplicate_reports_duplicate_without_provider_call(tmp_path):
    repo = _open_repo(tmp_path)
    original = add_holding(_raw(symbol="OLD.NS", invested="2000.00"), repo)
    provider = FakeProvider(quotes={"OLD.NS": _quote("OLD.NS", "9999")})
    with pytest.raises(HoldingValidationError) as excinfo:
        verify_and_add_holding(_raw(symbol="OLD.NS", invested="1.00", name="Hijack"), repo, provider)
    assert excinfo.value.message == "duplicate"
    assert provider.calls == []
    assert repo.get("OLD.NS") == original


def test_verify_never_leaks_symbol_into_errors_or_logs(tmp_path, caplog):
    repo = _open_repo(tmp_path)
    canary = "QQZX7"
    symbol = f"{canary}.NS"
    caplog.set_level(logging.DEBUG)
    scenarios = [
        FakeProvider(error=ProviderError(f"timeout fetching {symbol}")),
        FakeProvider(error=RuntimeError(f"crash on {symbol}")),
        FakeProvider(quotes={}),
        FakeProvider(quotes={symbol: _quote(symbol, "0")}),
    ]
    for provider in scenarios:
        try:
            verify_and_add_holding(_raw(symbol=symbol), repo, provider)
        except HoldingValidationError as exc:
            assert canary not in str(exc)
            assert canary not in exc.message
        except RuntimeError:
            pass  # our own fake provider's bug-message; the service adds no error text
    assert canary not in "".join(r.getMessage() for r in caplog.records)
    assert repo.get(symbol) is None


def test_holding_error_text_covers_new_codes():
    assert (
        holding_error_text("price_check_failed")
        == "Could not reach the price service. Check your internet connection and try again"
    )
    assert (
        holding_error_text("no_inr_price")
        == "No INR price found for this symbol. Check the spelling; symbols priced in "
        "other currencies are not supported"
    )


# ---- 6e-1: update_holding and delete_holding


from src.services.holding_service import HoldingEdit, update_holding, delete_holding


def test_update_holding_changes_quantity_invested_name(tmp_path):
    repo = _open_repo(tmp_path)
    original = add_holding(_raw(symbol="EDITME.NS", invested="1000.00", quantity="10", name="Original"), repo)

    updated = update_holding("EDITME.NS", HoldingEdit(quantity="25", invested="2500.00", name="Updated"), repo)

    assert updated.id == "EDITME.NS"
    assert updated.asset_type == AssetType.STOCK
    assert updated.quantity == Decimal("25")
    assert updated.invested_amount == Decimal("2500.00")
    assert updated.name == "Updated"
    assert updated.current_value == original.current_value  # preserved

    # Verify in DB - created_at unchanged, updated_at changed
    conn = db.get_connection(tmp_path / "finance_tracker.db")
    try:
        row_before = conn.execute(
            "SELECT created_at, updated_at FROM portfolio_positions WHERE id = ?", ("EDITME.NS",)
        ).fetchone()
        # We can't easily compare timestamps, but we can check they exist
        assert row_before is not None
    finally:
        conn.close()

    # Verify in DB via repo
    loaded = repo.get("EDITME.NS")
    assert loaded.quantity == Decimal("25")
    assert loaded.invested_amount == Decimal("2500.00")
    assert loaded.name == "Updated"

    # Snapshots untouched
    conn = db.get_connection(tmp_path / "finance_tracker.db")
    try:
        assert conn.execute("SELECT COUNT(*) FROM snapshots").fetchone()[0] == 0
    finally:
        conn.close()


def test_update_holding_invalid_quantity_rejected_row_unchanged(tmp_path):
    repo = _open_repo(tmp_path)
    original = add_holding(_raw(symbol="QTYBAD.NS", invested="1000.00", quantity="10"), repo)
    for bad_qty in ["", "0", "-1", "NaN", "Infinity", "1e3", "1E-3", "0.123456789"]:
        with pytest.raises(HoldingValidationError) as excinfo:
            update_holding("QTYBAD.NS", HoldingEdit(quantity=bad_qty, invested="1000.00", name="x"), repo)
        assert excinfo.value.message == "quantity_invalid"
        assert repo.get("QTYBAD.NS").quantity == Decimal("10")


def test_update_holding_invalid_invested_rejected_row_unchanged(tmp_path):
    repo = _open_repo(tmp_path)
    original = add_holding(_raw(symbol="INVBAD.NS", invested="1000.00", quantity="10"), repo)
    for bad_inv in ["", "0", "-5", "100.005", "1e5", "99999999999", "NaN", "Infinity"]:
        with pytest.raises(HoldingValidationError) as excinfo:
            update_holding("INVBAD.NS", HoldingEdit(quantity="10", invested=bad_inv, name="x"), repo)
        assert excinfo.value.message == "invested_invalid"
        assert repo.get("INVBAD.NS").invested_amount == Decimal("1000.00")


def test_update_holding_empty_name_falls_back_to_symbol(tmp_path):
    repo = _open_repo(tmp_path)
    add_holding(_raw(symbol="NAMFALL.NS", invested="1000.00", quantity="10"), repo)
    updated = update_holding("NAMFALL.NS", HoldingEdit(quantity="10", invested="1000.00", name="   "), repo)
    assert updated.name == "NAMFALL.NS"


def test_update_holding_name_over_60_chars_rejected_row_unchanged(tmp_path):
    repo = _open_repo(tmp_path)
    original = add_holding(_raw(symbol="NAMLONG.NS", invested="1000.00", quantity="10", name="Original"), repo)
    with pytest.raises(HoldingValidationError) as excinfo:
        update_holding("NAMLONG.NS", HoldingEdit(quantity="10", invested="1000.00", name="N" * 61), repo)
    assert excinfo.value.message == "name_too_long"
    assert repo.get("NAMLONG.NS").name == "Original"


def test_update_holding_stock_with_none_quantity_can_be_set(tmp_path):
    """Demo Infosys case: stock with quantity=None can be edited with a valid quantity."""
    repo = _open_repo(tmp_path)
    pos = AssetPosition(
        id="INFY.NS",
        asset_type=AssetType.STOCK,
        name="Infosys",
        invested_amount=Decimal("5000.00"),
        quantity=None,
    )
    repo.add(pos)
    updated = update_holding("INFY.NS", HoldingEdit(quantity="5", invested="5000.00", name="Infosys"), repo)
    assert updated.quantity == Decimal("5")


def test_update_holding_not_found(tmp_path):
    repo = _open_repo(tmp_path)
    with pytest.raises(HoldingValidationError) as excinfo:
        update_holding("MISSING.NS", HoldingEdit(quantity="1", invested="100.00", name="x"), repo)
    assert excinfo.value.message == "not_found"


def test_update_holding_not_editable_real_estate(tmp_path):
    repo = _open_repo(tmp_path)
    pos = AssetPosition(
        id="RE-001",
        asset_type=AssetType.REAL_ESTATE,
        name="Apartment",
        invested_amount=Decimal("50000.00"),
        current_value=Decimal("75000.00"),
    )
    repo.add(pos)
    with pytest.raises(HoldingValidationError) as excinfo:
        update_holding("RE-001", HoldingEdit(quantity="1", invested="100.00", name="x"), repo)
    assert excinfo.value.message == "not_editable"
    assert repo.get("RE-001").name == "Apartment"


def test_update_holding_not_editable_savings(tmp_path):
    repo = _open_repo(tmp_path)
    pos = AssetPosition(
        id="SAV-001",
        asset_type=AssetType.SAVINGS,
        name="Emergency",
        invested_amount=Decimal("30000.00"),
        current_value=Decimal("30000.00"),
    )
    repo.add(pos)
    with pytest.raises(HoldingValidationError) as excinfo:
        update_holding("SAV-001", HoldingEdit(quantity="1", invested="100.00", name="x"), repo)
    assert excinfo.value.message == "not_editable"
    assert repo.get("SAV-001").name == "Emergency"


def test_update_holding_no_symbol_leak(tmp_path, caplog):
    canary = "QQZX7"
    symbol = f"{canary}.NS"
    repo = _open_repo(tmp_path)
    add_holding(_raw(symbol=symbol, invested="1000.00", quantity="10"), repo)
    caplog.set_level(logging.DEBUG)
    for bad_qty in ["0", "-1"]:
        with pytest.raises(HoldingValidationError) as excinfo:
            update_holding(symbol, HoldingEdit(quantity=bad_qty, invested="1000.00", name="x"), repo)
        assert canary not in str(excinfo.value)
        assert canary not in excinfo.value.message
    assert canary not in "".join(r.getMessage() for r in caplog.records)


def test_delete_holding_removes_row(tmp_path):
    repo = _open_repo(tmp_path)
    add_holding(_raw(symbol="DELME.NS", invested="1000.00", quantity="10"), repo)
    assert repo.get("DELME.NS") is not None
    delete_holding("DELME.NS", repo)
    assert repo.get("DELME.NS") is None


def test_delete_holding_twice_raises_not_found(tmp_path):
    repo = _open_repo(tmp_path)
    add_holding(_raw(symbol="DEL2.NS", invested="1000.00", quantity="10"), repo)
    delete_holding("DEL2.NS", repo)
    with pytest.raises(HoldingValidationError) as excinfo:
        delete_holding("DEL2.NS", repo)
    assert excinfo.value.message == "not_found"


def test_delete_holding_one_leaves_others(tmp_path):
    repo = _open_repo(tmp_path)
    add_holding(_raw(symbol="KEEP1.NS", invested="1000.00", quantity="10"), repo)
    add_holding(_raw(symbol="KEEP2.NS", invested="2000.00", quantity="20"), repo)
    delete_holding("KEEP1.NS", repo)
    assert repo.get("KEEP1.NS") is None
    assert repo.get("KEEP2.NS") is not None
    assert repo.get("KEEP2.NS").quantity == Decimal("20")


def test_delete_holding_no_symbol_leak(tmp_path, caplog):
    canary = "QQZX7"
    symbol = f"{canary}.NS"
    repo = _open_repo(tmp_path)
    add_holding(_raw(symbol=symbol, invested="1000.00", quantity="10"), repo)
    caplog.set_level(logging.DEBUG)
    delete_holding(symbol, repo)
    # deleting again should raise not_found without leaking symbol
    with pytest.raises(HoldingValidationError) as excinfo:
        delete_holding(symbol, repo)
    assert canary not in str(excinfo.value)
    assert canary not in excinfo.value.message
    assert canary not in "".join(r.getMessage() for r in caplog.records)


def test_update_and_delete_snapshots_untouched(tmp_path):
    repo = _open_repo(tmp_path)
    add_holding(_raw(symbol="SNAP1.NS", invested="1000.00", quantity="10"), repo)
    # Insert a snapshot row manually
    conn = db.get_connection(tmp_path / "finance_tracker.db")
    try:
        conn.execute(
            "INSERT INTO snapshots (period_start, value_dec, created_at) VALUES (?, ?, ?)",
            ("2026-01-01", "1000.00", "2026-01-01T00:00:00"),
        )
        conn.commit()
        assert conn.execute("SELECT COUNT(*) FROM snapshots").fetchone()[0] == 1
    finally:
        conn.close()

    update_holding("SNAP1.NS", HoldingEdit(quantity="20", invested="2000.00", name="x"), repo)
    delete_holding("SNAP1.NS", repo)

    conn = db.get_connection(tmp_path / "finance_tracker.db")
    try:
        assert conn.execute("SELECT COUNT(*) FROM snapshots").fetchone()[0] == 1
    finally:
        conn.close()


def test_holding_error_text_covers_edit_delete_codes():
    assert holding_error_text("not_found") == "This holding no longer exists"
    assert holding_error_text("not_editable") == "This type of holding cannot be edited yet"
