"""Application context: wires config, database, repos, cache, and provider.

Built once at startup by ``main.py``. This is the only place where the
layers are assembled, so the UI and services never reach into storage or
config themselves.

A malformed config file must not stop the app: :func:`load_config` is strict,
so the fallback to defaults and the visible error happen here, at the
application boundary. The user's file is never rewritten.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import timedelta
from typing import Optional

from src.config import DEFAULTS, AppConfig, load_config
from src.errors import ConfigError
from src.providers import create_provider
from src.providers.base import MarketDataProvider
from src.storage import db
from src.storage.cache import Cache
from src.storage.repositories import (
    PortfolioRepo,
    PriceCacheRepo,
    SettingsRepo,
    SnapshotRepo,
)

logger = logging.getLogger(__name__)


@dataclass
class AppContext:
    """All wired-up dependencies for a running application."""

    config: AppConfig
    provider: MarketDataProvider
    cache: Cache
    portfolio_repo: PortfolioRepo
    price_cache_repo: PriceCacheRepo
    settings_repo: SettingsRepo
    snapshot_repo: SnapshotRepo
    config_error: Optional[str] = None
    demo_mode: bool = False
    provider_name: str = "yahoo"


def load_config_with_fallback(path=None) -> tuple[AppConfig, Optional[str]]:
    """Load config, falling back to defaults when the file is invalid.

    Returns the config plus an error message to surface to the user, or
    ``None`` when the file loaded cleanly. The file itself is never modified.
    """
    try:
        return load_config(path), None
    except ConfigError as exc:
        logger.error("configuration invalid, falling back to defaults: %s", exc)
        return DEFAULTS, str(exc)


def build_context(
    *,
    provider_name: str = "yahoo",
    db_path=None,
    config_path=None,
    demo_mode: bool = False,
) -> AppContext:
    """Load config, open the database, and wire every dependency together."""
    config, config_error = load_config_with_fallback(config_path)
    logger.info("config ready: price ttl %d minutes", config.price_ttl_minutes)

    # Open connection for migrations/backup, then close it.
    # Repos will open their own connections via get_connection() per call.
    conn = db.open_database(db_path)
    version = conn.execute("PRAGMA user_version").fetchone()[0]
    logger.info("database ready at schema version %d", version)
    conn.close()

    price_cache_repo = PriceCacheRepo(db_path)
    provider = create_provider(provider_name)
    cache = Cache(
        price_cache_repo=price_cache_repo,
        provider=provider,
        ttl=timedelta(minutes=config.price_ttl_minutes),
    )

    return AppContext(
        config=config,
        provider=provider,
        cache=cache,
        portfolio_repo=PortfolioRepo(db_path),
        price_cache_repo=price_cache_repo,
        settings_repo=SettingsRepo(db_path),
        snapshot_repo=SnapshotRepo(db_path),
        config_error=config_error,
        demo_mode=demo_mode,
        provider_name=provider_name,
    )