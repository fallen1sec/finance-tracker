"""Validation and creation of new stock/crypto holdings from raw form text.

Service layer only: never imports UI modules, the storage layer directly,
or third-party market-data libraries. Errors carry stable codes (mapped to
display wording in the UI formatting module); no error message ever
contains the typed symbol or other position data.
"""

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from src.errors import FinanceTrackerError, ProviderError, StorageError
from src.models import AssetPosition, AssetType

_SYMBOL_MAX_LEN = 20
_SYMBOL_ALLOWED_CHARS = set("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.-&")
_SYMBOL_SUFFIXES = (".NS", ".BO", "-INR")
_NAME_MAX_LEN = 60
_QUANTITY_MAX_DECIMALS = 8
_INVESTED_MAX_DECIMALS = 2
_INVESTED_LIMIT = Decimal("10000000000")


@dataclass(frozen=True)
class HoldingInput:
    """Raw form text for a new holding, exactly as typed by the user."""

    symbol: str
    quantity: str
    invested: str
    name: str


class HoldingValidationError(FinanceTrackerError):
    """Validation failure carrying a stable code in ``message``.

    The code (not display wording) is user-safe: it never contains the
    typed symbol or any other position data.
    """

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.message = code


def _parse_symbol(raw: str) -> str:
    symbol = raw.strip().upper()
    if not symbol or len(symbol) > _SYMBOL_MAX_LEN:
        raise HoldingValidationError("symbol_invalid")
    if not all(ch in _SYMBOL_ALLOWED_CHARS for ch in symbol):
        raise HoldingValidationError("symbol_invalid")
    matched_suffix = None
    for suffix in _SYMBOL_SUFFIXES:
        if symbol.endswith(suffix):
            matched_suffix = suffix
            break
    if matched_suffix is None or len(symbol) == len(matched_suffix):
        raise HoldingValidationError("symbol_invalid")
    return symbol


def _parse_decimal(raw: str, code: str, max_decimals: int) -> Decimal:
    """Parse a positive, finite plain decimal; raise ``code`` on anything else."""
    text = raw.strip()
    if "e" in text or "E" in text:
        raise HoldingValidationError(code)
    try:
        value = Decimal(text)
    except InvalidOperation:
        raise HoldingValidationError(code)
    exponent = value.as_tuple().exponent
    if not value.is_finite() or not isinstance(exponent, int):
        raise HoldingValidationError(code)
    if value <= 0:
        raise HoldingValidationError(code)
    if -exponent > max_decimals:
        raise HoldingValidationError(code)
    return value


def parse_holding(raw: HoldingInput) -> AssetPosition:
    """Turn raw form text into a validated :class:`AssetPosition`.

    Validates symbol, then quantity, then invested amount, then name.
    Raises :class:`HoldingValidationError` with the first failing code.
    """
    symbol = _parse_symbol(raw.symbol)
    quantity = _parse_decimal(raw.quantity, "quantity_invalid", _QUANTITY_MAX_DECIMALS)
    invested = _parse_decimal(raw.invested, "invested_invalid", _INVESTED_MAX_DECIMALS)
    if invested > _INVESTED_LIMIT:
        raise HoldingValidationError("invested_invalid")
    name = raw.name.strip()
    if not name:
        name = symbol
    if len(name) > _NAME_MAX_LEN:
        raise HoldingValidationError("name_too_long")
    asset_type = AssetType.CRYPTO if symbol.endswith("-INR") else AssetType.STOCK
    return AssetPosition(
        id=symbol,
        asset_type=asset_type,
        name=name,
        invested_amount=invested,
        quantity=quantity,
    )


def add_holding(raw: HoldingInput, repo) -> AssetPosition:
    """Validate and persist a new holding via ``repo.add``.

    A ``StorageError`` from ``repo.add`` (duplicate id) propagates
    unchanged; it is the repository's own symbol-safe message.
    """
    position = parse_holding(raw)
    repo.add(position)
    return position


def verify_and_add_holding(raw: HoldingInput, repo, provider) -> AssetPosition:
    """Validate input, confirm a live INR price exists, then persist.

    Step order is the contract: invalid input never reaches the provider,
    a duplicate never triggers a fetch, and a provider outage (the only
    caught exception) becomes ``price_check_failed`` with nothing saved.
    Any other provider exception propagates as the bug it is. The quote
    itself is never stored or logged.
    """
    position = parse_holding(raw)
    if repo.get(position.id) is not None:
        raise HoldingValidationError("duplicate")
    try:
        quotes = provider.get_quotes([position.id])
    except ProviderError:
        raise HoldingValidationError("price_check_failed")
    quote = quotes.get(position.id)
    if quote is None or quote.price <= 0:
        raise HoldingValidationError("no_inr_price")
    repo.add(position)
    return position


@dataclass(frozen=True)
class HoldingEdit:
    """Raw form text for editing an existing holding."""

    quantity: str
    invested: str
    name: str


def update_holding(position_id: str, edit: HoldingEdit, repo) -> AssetPosition:
    """Update an existing stock/crypto holding with new values.

    The id and asset_type are immutable; only quantity, invested amount,
    and name may change. Validation reuses the same rules as add_holding.
    """
    existing = repo.get(position_id)
    if existing is None:
        raise HoldingValidationError("not_found")
    if existing.asset_type not in (AssetType.STOCK, AssetType.CRYPTO):
        raise HoldingValidationError("not_editable")

    # Reuse the same validation helpers as parse_holding
    quantity = _parse_decimal(edit.quantity, "quantity_invalid", _QUANTITY_MAX_DECIMALS)
    invested = _parse_decimal(edit.invested, "invested_invalid", _INVESTED_MAX_DECIMALS)
    if invested > _INVESTED_LIMIT:
        raise HoldingValidationError("invested_invalid")
    name = edit.name.strip()
    if not name:
        name = existing.id
    if len(name) > _NAME_MAX_LEN:
        raise HoldingValidationError("name_too_long")

    updated = AssetPosition(
        id=existing.id,
        asset_type=existing.asset_type,
        name=name,
        invested_amount=invested,
        quantity=quantity,
        current_value=existing.current_value,
    )
    repo.update(updated)
    return updated


def delete_holding(position_id: str, repo) -> None:
    """Delete a holding by id. Raises if not found."""
    if not repo.delete(position_id):
        raise HoldingValidationError("not_found")
