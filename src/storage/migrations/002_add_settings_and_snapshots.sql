CREATE TABLE settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
) STRICT;

CREATE TABLE snapshots (
    id INTEGER PRIMARY KEY,
    period_start TEXT NOT NULL,
    value_dec TEXT NOT NULL CHECK (value_dec NOT GLOB '*[eE]*'),
    created_at TEXT NOT NULL
) STRICT;
