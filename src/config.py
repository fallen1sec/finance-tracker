"""Application configuration for the Finance Tracker.

Configuration lives as a TOML file at the platformdirs config path
(``config_dir("finance-tracker") / "config.toml"``). It is read with the
standard-library ``tomllib`` and written atomically with ``tomli_w``.

Money-like values are stored as strings in the file and parsed to
``Decimal`` on load; no floats come from configuration. API keys are
environment variables only and are never read from or written to the
config file or the database.
"""

from __future__ import annotations

import logging
import os
import stat
import tempfile
import tomllib
from dataclasses import dataclass, field, fields, replace
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Optional

from platformdirs import PlatformDirs
from tomli_w import dump as _tomli_dump

from src.errors import ConfigError

logger = logging.getLogger(__name__)

APP_NAME = "finance-tracker"

# Environment variable names hold API keys. They are read by providers only
# and never by this module; the config file and database never see them.
API_KEY_ENV_VARS = ("FINANCE_TRACKER_API_KEY",)


@dataclass(frozen=True)
class AppConfig:
    """Frozen application configuration with sensible defaults."""

    price_ttl_minutes: int = 15
    display_currency: str = "INR"
    watchlist: list[str] = field(default_factory=lambda: ["^NSEI"])


DEFAULTS = AppConfig()


def config_path() -> Path:
    """Return the default config file path (the file may not exist)."""
    return Path(PlatformDirs(APP_NAME).user_config_dir) / "config.toml"


def _field_is_money(field) -> bool:
    """A field is money-like when its type annotation is ``Decimal``."""
    type_annotation = field.type
    if isinstance(type_annotation, str):
        return type_annotation in {"Decimal", "decimal.Decimal"}
    return type_annotation is Decimal


def _validate_value(key: str, value: Any) -> Any:
    """Validate a raw TOML value for a known non-money field."""
    if key == "price_ttl_minutes":
        if isinstance(value, bool) or not isinstance(value, int):
            raise ConfigError(
                f"invalid value for {key!r}: expected an integer, got {value!r}"
            )
        if value <= 0:
            raise ConfigError(
                f"invalid value for {key!r}: must be > 0, got {value}"
            )
        return value
    if key == "display_currency":
        if not isinstance(value, str) or not value.strip():
            raise ConfigError(
                f"invalid value for {key!r}: expected a non-empty string, got {value!r}"
            )
        return value
    if key == "watchlist":
        if not isinstance(value, list) or not all(
            isinstance(symbol, str) and symbol for symbol in value
        ):
            raise ConfigError(
                f"invalid value for {key!r}: expected a non-empty list of symbols, got {value!r}"
            )
        return value
    return value


def _coerce_money(key: str, value: Any) -> Decimal:
    """Parse a money string into ``Decimal``, rejecting non-strings."""
    if isinstance(value, bool) or not isinstance(value, str):
        raise ConfigError(
            f"invalid value for {key!r}: money values must be strings in the "
            f"config file, got {value!r}"
        )
    try:
        return Decimal(value)
    except InvalidOperation as exc:
        raise ConfigError(
            f"invalid value for {key!r}: {value!r} is not a valid decimal amount"
        ) from exc


def load_config(
    path: Optional[Path | str] = None,
    defaults: Optional[AppConfig] = None,
) -> AppConfig:
    """Load configuration, merging file values over ``defaults``.

    A missing file returns ``defaults`` unchanged (the file is not created
    until the user saves). Malformed TOML or invalid values raise
    :class:`~src.errors.ConfigError` with a specific message; the existing
    file is never overwritten or deleted. Unknown keys are ignored with a
    logged warning.
    """
    defaults = DEFAULTS if defaults is None else defaults
    file_path = Path(path) if path is not None else config_path()
    if not file_path.exists():
        return defaults

    try:
        with file_path.open("rb") as handle:
            raw = tomllib.load(handle)
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(f"malformed TOML in {file_path}: {exc}") from exc
    except OSError as exc:
        raise ConfigError(f"could not read config file {file_path}: {exc}") from exc

    money_fields = {f.name for f in fields(defaults) if _field_is_money(f)}
    known = {f.name for f in fields(defaults)}
    values: dict[str, Any] = {}
    for key, value in raw.items():
        if key not in known:
            logger.warning("unknown config key %r in %s; ignoring", key, file_path)
            continue
        if key in money_fields:
            value = _coerce_money(key, value)
        else:
            value = _validate_value(key, value)
        values[key] = value

    try:
        return replace(defaults, **values)
    except TypeError as exc:
        raise ConfigError(
            f"could not apply config values from {file_path}: {exc}"
        ) from exc


def _dump_value(field, value: Any) -> Any:
    """Serialize a field value for TOML, rendering money as a string."""
    if _field_is_money(field):
        return format(value, "f")
    return value


def save_config(
    config: AppConfig,
    path: Optional[Path | str] = None,
) -> Path:
    """Atomically write ``config`` to ``path`` (default: :func:`config_path`).

    Writes to a temp file in the same directory using :func:`tempfile.mkstemp`,
    which creates the file with mode ``0o600`` atomically. Then :func:`os.replace`
    moves it into place. The existing file is never touched until the replace succeeds.
    """
    file_path = Path(path) if path is not None else config_path()
    file_path.parent.mkdir(parents=True, exist_ok=True)
    data = {f.name: _dump_value(f, getattr(config, f.name)) for f in fields(config)}

    fd, tmp_name = tempfile.mkstemp(
        dir=str(file_path.parent), prefix=".config.", suffix=".tmp"
    )
    try:
        with os.fdopen(fd, "wb") as handle:
            _tomli_dump(data, handle)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, file_path)
    except BaseException:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise
    return file_path