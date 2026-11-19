CREATE TABLE IF NOT EXISTS news_items (
    id INTEGER PRIMARY KEY,
    symbol TEXT NOT NULL,
    headline TEXT NOT NULL,
    source TEXT NOT NULL,
    url TEXT NOT NULL,
    published_at TEXT NOT NULL,
    fetched_at TEXT NOT NULL
) STRICT;
