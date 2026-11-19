CREATE TABLE portfolio_positions (
    id TEXT PRIMARY KEY,
    asset_type TEXT NOT NULL CHECK (asset_type IN ('stock', 'crypto', 'real_estate', 'savings')),
    name TEXT NOT NULL,
    invested_paise INTEGER NOT NULL CHECK (invested_paise >= 0),
    current_value_paise INTEGER,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    CHECK (current_value_paise IS NULL OR current_value_paise >= 0)
) STRICT;

CREATE TABLE price_cache (
    symbol TEXT PRIMARY KEY,
    price_dec TEXT NOT NULL CHECK (price_dec NOT GLOB '*[eE]*'),
    currency TEXT NOT NULL DEFAULT 'INR',
    fetched_at TEXT NOT NULL,
    source TEXT NOT NULL
) STRICT;

CREATE TABLE news_items (
    id INTEGER PRIMARY KEY,
    symbol TEXT NOT NULL,
    headline TEXT NOT NULL,
    source TEXT NOT NULL,
    url TEXT NOT NULL,
    published_at TEXT NOT NULL,
    fetched_at TEXT NOT NULL
) STRICT;
