"""Database schema definitions."""

SCHEMA_SQL = """
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;
PRAGMA cache_size=-8000;

-- Canonical items from d2data game files
CREATE TABLE IF NOT EXISTS items (
    id              INTEGER PRIMARY KEY,
    name            TEXT NOT NULL,
    base_type       TEXT,
    category        TEXT NOT NULL,
    subcategory     TEXT,
    quality         TEXT,
    inv_width       INTEGER NOT NULL DEFAULT 1,
    inv_height      INTEGER NOT NULL DEFAULT 1,
    max_stack       INTEGER DEFAULT 1,
    can_be_ethereal INTEGER DEFAULT 0,
    min_sockets     INTEGER DEFAULT 0,
    max_sockets     INTEGER DEFAULT 0,
    d2data_key      TEXT UNIQUE,
    created_at      TEXT DEFAULT (datetime('now')),
    updated_at      TEXT DEFAULT (datetime('now'))
);

-- FTS5 index for fast item name search
CREATE VIRTUAL TABLE IF NOT EXISTS items_fts USING fts5(
    name,
    base_type,
    category,
    content='items',
    content_rowid='id',
    tokenize='porter unicode61'
);

-- Triggers to keep FTS in sync
CREATE TRIGGER IF NOT EXISTS items_ai AFTER INSERT ON items BEGIN
    INSERT INTO items_fts(rowid, name, base_type, category)
    VALUES (new.id, new.name, new.base_type, new.category);
END;

CREATE TRIGGER IF NOT EXISTS items_ad AFTER DELETE ON items BEGIN
    INSERT INTO items_fts(items_fts, rowid, name, base_type, category)
    VALUES ('delete', old.id, old.name, old.base_type, old.category);
END;

CREATE TRIGGER IF NOT EXISTS items_au AFTER UPDATE ON items BEGIN
    INSERT INTO items_fts(items_fts, rowid, name, base_type, category)
    VALUES ('delete', old.id, old.name, old.base_type, old.category);
    INSERT INTO items_fts(rowid, name, base_type, category)
    VALUES (new.id, new.name, new.base_type, new.category);
END;

-- Stat ranges for uniques/sets (from d2data)
CREATE TABLE IF NOT EXISTS item_stat_ranges (
    id              INTEGER PRIMARY KEY,
    item_id         INTEGER NOT NULL REFERENCES items(id),
    stat_name       TEXT NOT NULL,
    min_value       REAL,
    max_value       REAL,
    is_variable     INTEGER DEFAULT 1,
    UNIQUE(item_id, stat_name)
);

-- Economy context
CREATE TABLE IF NOT EXISTS economies (
    id              INTEGER PRIMARY KEY,
    name            TEXT NOT NULL UNIQUE,
    is_active       INTEGER DEFAULT 1
);

-- Seed economies
INSERT OR IGNORE INTO economies (name) VALUES
    ('Ladder SC'), ('Ladder HC'), ('Non-Ladder SC'), ('Non-Ladder HC');

-- Price observations from trade sites
CREATE TABLE IF NOT EXISTS price_observations (
    id              INTEGER PRIMARY KEY,
    item_id         INTEGER NOT NULL REFERENCES items(id),
    economy_id      INTEGER NOT NULL REFERENCES economies(id),
    source          TEXT NOT NULL,
    price_hr        REAL,
    price_fg        REAL,
    price_raw       TEXT,
    roll_quality    REAL,
    is_ethereal     INTEGER DEFAULT 0,
    listing_date    TEXT,
    scraped_at      TEXT DEFAULT (datetime('now'))
);

-- Aggregated price summary
CREATE TABLE IF NOT EXISTS price_summary (
    id              INTEGER PRIMARY KEY,
    item_id         INTEGER NOT NULL REFERENCES items(id),
    economy_id      INTEGER NOT NULL REFERENCES economies(id),
    avg_price_hr    REAL,
    median_price_hr REAL,
    ceiling_hr      REAL,
    floor_hr        REAL,
    avg_price_fg    REAL,
    observation_count INTEGER DEFAULT 0,
    trade_frequency TEXT,
    last_updated    TEXT DEFAULT (datetime('now')),
    UNIQUE(item_id, economy_id)
);

-- Rune exchange rates
CREATE TABLE IF NOT EXISTS rune_rates (
    id              INTEGER PRIMARY KEY,
    rune_name       TEXT NOT NULL,
    hr_value        REAL NOT NULL,
    fg_value        REAL,
    economy_id      INTEGER NOT NULL REFERENCES economies(id),
    updated_at      TEXT DEFAULT (datetime('now')),
    UNIQUE(rune_name, economy_id)
);

-- Forum Gold to HR conversion
CREATE TABLE IF NOT EXISTS fg_hr_rates (
    id              INTEGER PRIMARY KEY,
    economy_id      INTEGER NOT NULL REFERENCES economies(id),
    fg_per_ber      REAL NOT NULL,
    updated_at      TEXT DEFAULT (datetime('now'))
);

-- Item name aliases for cross-site normalization
CREATE TABLE IF NOT EXISTS item_aliases (
    id              INTEGER PRIMARY KEY,
    item_id         INTEGER NOT NULL REFERENCES items(id),
    alias           TEXT NOT NULL UNIQUE,
    source          TEXT
);

-- User's scan history
CREATE TABLE IF NOT EXISTS scan_history (
    id              INTEGER PRIMARY KEY,
    item_id         INTEGER REFERENCES items(id),
    raw_ocr_text    TEXT,
    recognized_name TEXT,
    match_confidence REAL,
    roll_quality    REAL,
    valuation_hr    REAL,
    economy_id      INTEGER REFERENCES economies(id),
    screenshot_hash TEXT,
    scanned_at      TEXT DEFAULT (datetime('now'))
);

-- Indexes
CREATE INDEX IF NOT EXISTS idx_price_obs_item_econ ON price_observations(item_id, economy_id);
CREATE INDEX IF NOT EXISTS idx_price_obs_scraped ON price_observations(scraped_at);
CREATE INDEX IF NOT EXISTS idx_price_summary_item ON price_summary(item_id, economy_id);
CREATE INDEX IF NOT EXISTS idx_scan_history_time ON scan_history(scanned_at);
CREATE INDEX IF NOT EXISTS idx_items_category ON items(category);
CREATE INDEX IF NOT EXISTS idx_items_name ON items(name);
CREATE INDEX IF NOT EXISTS idx_item_aliases_alias ON item_aliases(alias);
"""
