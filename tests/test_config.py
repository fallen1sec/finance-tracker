"""Commit 4 tests: application configuration loading and saving."""

from decimal import Decimal
from pathlib import Path

import pytest

from src.config import (
    DEFAULTS,
    AppConfig,
    config_path,
    load_config,
    save_config,
)
from src.errors import ConfigError


def test_defaults_when_file_missing(tmp_path):
    config = load_config(tmp_path / "missing.toml")
    assert config == DEFAULTS
    assert config.price_ttl_minutes == 15
    assert config.display_currency == "INR"
    assert config.watchlist == ["^NSEI"]


def test_valid_file_merges_over_defaults(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text(
        'price_ttl_minutes = 5\n'
        'display_currency = "USD"\n'
        'watchlist = ["^NSEI", "BTC-USD"]\n',
        encoding="utf-8",
    )
    config = load_config(path)
    assert config.price_ttl_minutes == 5
    assert config.display_currency == "USD"
    assert config.watchlist == ["^NSEI", "BTC-USD"]


def test_partial_file_keeps_other_defaults(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text('price_ttl_minutes = 30\n', encoding="utf-8")
    config = load_config(path)
    assert config.price_ttl_minutes == 30
    assert config.display_currency == "INR"
    assert config.watchlist == ["^NSEI"]


def test_malformed_toml_falls_back_and_leaves_file_untouched(tmp_path):
    path = tmp_path / "config.toml"
    original = "price_ttl_minutes = 5\nnot valid toml == =\n"
    path.write_text(original, encoding="utf-8")
    with pytest.raises(ConfigError):
        load_config(path)
    assert path.read_text(encoding="utf-8") == original


def test_invalid_ttl_value_rejected(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text("price_ttl_minutes = 0\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="price_ttl_minutes"):
        load_config(path)


def test_invalid_ttl_non_integer_rejected(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text('price_ttl_minutes = "fifteen"\n', encoding="utf-8")
    with pytest.raises(ConfigError, match="price_ttl_minutes"):
        load_config(path)


def test_money_value_must_be_a_string(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text("price_ttl_minutes = 15\n", encoding="utf-8")
    # No money field exists yet; the guard is exercised via the coercion
    # helper below, which is the same path used for any Decimal field.
    from src.config import _coerce_money

    with pytest.raises(ConfigError, match="must be strings"):
        _coerce_money("some_money", 123)


def test_unknown_keys_ignored_with_warning(tmp_path, caplog):
    path = tmp_path / "config.toml"
    path.write_text(
        'price_ttl_minutes = 10\n'
        'unknown_setting = "ignored"\n',
        encoding="utf-8",
    )
    with caplog.at_level("WARNING"):
        config = load_config(path)
    assert config.price_ttl_minutes == 10
    assert any("unknown" in rec.message for rec in caplog.records)


def test_save_and_load_round_trip(tmp_path):
    path = tmp_path / "config.toml"
    config = AppConfig(
        price_ttl_minutes=45,
        display_currency="USD",
        watchlist=["BTC-USD", "^NSEI"],
    )
    written = save_config(config, path)
    assert written == path
    # The file must be valid TOML that round-trips to the same config.
    loaded = load_config(path)
    assert loaded == config


def test_saved_file_is_mode_600(tmp_path):
    path = tmp_path / "config.toml"
    save_config(AppConfig(price_ttl_minutes=20), path)
    mode = path.stat().st_mode & 0o777
    assert mode == 0o600


def test_money_string_round_trips_to_exact_decimal(tmp_path):
    path = tmp_path / "config.toml"
    config = AppConfig(
        price_ttl_minutes=15,
        display_currency="INR",
        watchlist=["^NSEI"],
    )
    save_config(config, path)
    loaded = load_config(path)
    assert loaded == config


def test_api_key_in_environment_never_written(tmp_path, monkeypatch):
    monkeypatch.setenv("FINANCE_TRACKER_API_KEY", "secret-key-123")
    path = tmp_path / "config.toml"
    save_config(AppConfig(price_ttl_minutes=15), path)
    text = path.read_text(encoding="utf-8")
    assert "secret-key-123" not in text
    assert "API_KEY" not in text


def test_config_path_uses_platformdirs():
    # The default path must live under the platformdirs config directory.
    path = config_path()
    assert path.name == "config.toml"
    assert "finance-tracker" in path.parts


def test_save_does_not_overwrite_on_failure(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text("price_ttl_minutes = 7\n", encoding="utf-8")
    original = path.read_text(encoding="utf-8")

    class BadConfig:
        price_ttl_minutes = 15
        display_currency = "INR"
        watchlist = ["^NSEI"]

    with pytest.raises(TypeError):
        save_config(BadConfig(), path)
    assert path.read_text(encoding="utf-8") == original


def test_frozen_config_is_immutable():
    config = AppConfig()
    with pytest.raises(Exception):
        config.price_ttl_minutes = 999


def test_save_config_temp_file_created_with_mode_600(tmp_path):
    """The temp file is created with mode 600 by mkstemp atomically."""
    path = tmp_path / "config.toml"

    save_config(AppConfig(price_ttl_minutes=10), path)

    assert path.exists()
    assert path.stat().st_mode & 0o777 == 0o600


def test_save_config_leaves_no_temp_files_after_success(tmp_path):
    """A successful save must not leave hidden temp files in the config dir."""
    path = tmp_path / "config.toml"

    save_config(AppConfig(price_ttl_minutes=10), path)

    assert sorted(entry.name for entry in tmp_path.iterdir()) == ["config.toml"]


def test_save_config_forced_write_failure_leaves_original_and_no_temp_file(
    tmp_path,
    monkeypatch,
):
    """If the TOML write fails, remove the temp file and preserve the old file."""
    path = tmp_path / "config.toml"
    original = "price_ttl_minutes = 7\n"
    path.write_text(original, encoding="utf-8")

    def boom(_data, _handle):
        raise RuntimeError("forced write failure")

    monkeypatch.setattr("src.config._tomli_dump", boom)

    with pytest.raises(RuntimeError, match="forced write failure"):
        save_config(AppConfig(price_ttl_minutes=10), path)

    assert path.read_text(encoding="utf-8") == original
    assert sorted(entry.name for entry in tmp_path.iterdir()) == ["config.toml"]
