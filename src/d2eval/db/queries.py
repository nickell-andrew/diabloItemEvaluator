"""Named database query functions."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from typing import Any


@dataclass
class ItemRecord:
    id: int
    name: str
    base_type: str | None
    category: str
    subcategory: str | None
    quality: str | None
    inv_width: int
    inv_height: int
    max_stack: int
    can_be_ethereal: bool
    min_sockets: int
    max_sockets: int


@dataclass
class PriceSummaryRecord:
    item_id: int
    economy_id: int
    avg_price_hr: float | None
    median_price_hr: float | None
    ceiling_hr: float | None
    floor_hr: float | None
    avg_price_fg: float | None
    observation_count: int
    trade_frequency: str | None
    last_updated: str | None


@dataclass
class StatRange:
    stat_name: str
    min_value: float | None
    max_value: float | None
    is_variable: bool


def _row_to_item(row: sqlite3.Row) -> ItemRecord:
    return ItemRecord(
        id=row["id"],
        name=row["name"],
        base_type=row["base_type"],
        category=row["category"],
        subcategory=row["subcategory"],
        quality=row["quality"],
        inv_width=row["inv_width"],
        inv_height=row["inv_height"],
        max_stack=row["max_stack"],
        can_be_ethereal=bool(row["can_be_ethereal"]),
        min_sockets=row["min_sockets"],
        max_sockets=row["max_sockets"],
    )


# -- Item queries --


def get_item_by_id(conn: sqlite3.Connection, item_id: int) -> ItemRecord | None:
    row = conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
    return _row_to_item(row) if row else None


def get_item_by_name(conn: sqlite3.Connection, name: str) -> ItemRecord | None:
    row = conn.execute(
        "SELECT * FROM items WHERE name = ? COLLATE NOCASE", (name,)
    ).fetchone()
    return _row_to_item(row) if row else None


def search_items_fts(
    conn: sqlite3.Connection, query: str, limit: int = 10
) -> list[ItemRecord]:
    """Full-text search for items by name."""
    rows = conn.execute(
        """
        SELECT i.* FROM items i
        JOIN items_fts ON items_fts.rowid = i.id
        WHERE items_fts MATCH ?
        ORDER BY rank
        LIMIT ?
        """,
        (query, limit),
    ).fetchall()
    return [_row_to_item(r) for r in rows]


def search_items_by_alias(
    conn: sqlite3.Connection, alias: str
) -> ItemRecord | None:
    """Look up an item by its alias."""
    row = conn.execute(
        """
        SELECT i.* FROM items i
        JOIN item_aliases a ON a.item_id = i.id
        WHERE a.alias = ? COLLATE NOCASE
        """,
        (alias,),
    ).fetchone()
    return _row_to_item(row) if row else None


def get_items_by_category(
    conn: sqlite3.Connection, category: str
) -> list[ItemRecord]:
    rows = conn.execute(
        "SELECT * FROM items WHERE category = ?", (category,)
    ).fetchall()
    return [_row_to_item(r) for r in rows]


# -- Insert operations --


def insert_item(conn: sqlite3.Connection, **kwargs: Any) -> int:
    cols = ", ".join(kwargs.keys())
    placeholders = ", ".join(["?"] * len(kwargs))
    cursor = conn.execute(
        f"INSERT OR IGNORE INTO items ({cols}) VALUES ({placeholders})",
        list(kwargs.values()),
    )
    return cursor.lastrowid or 0


def insert_stat_range(
    conn: sqlite3.Connection,
    item_id: int,
    stat_name: str,
    min_value: float | None,
    max_value: float | None,
    is_variable: bool = True,
) -> None:
    conn.execute(
        """INSERT OR REPLACE INTO item_stat_ranges
           (item_id, stat_name, min_value, max_value, is_variable)
           VALUES (?, ?, ?, ?, ?)""",
        (item_id, stat_name, min_value, max_value, int(is_variable)),
    )


def insert_alias(
    conn: sqlite3.Connection, item_id: int, alias: str, source: str = "manual"
) -> None:
    conn.execute(
        "INSERT OR IGNORE INTO item_aliases (item_id, alias, source) VALUES (?, ?, ?)",
        (item_id, alias, source),
    )


def insert_price_observation(conn: sqlite3.Connection, **kwargs: Any) -> int:
    cols = ", ".join(kwargs.keys())
    placeholders = ", ".join(["?"] * len(kwargs))
    cursor = conn.execute(
        f"INSERT INTO price_observations ({cols}) VALUES ({placeholders})",
        list(kwargs.values()),
    )
    return cursor.lastrowid or 0


# -- Price queries --


def get_price_summary(
    conn: sqlite3.Connection, item_id: int, economy_id: int
) -> PriceSummaryRecord | None:
    row = conn.execute(
        "SELECT * FROM price_summary WHERE item_id = ? AND economy_id = ?",
        (item_id, economy_id),
    ).fetchone()
    if not row:
        return None
    return PriceSummaryRecord(
        item_id=row["item_id"],
        economy_id=row["economy_id"],
        avg_price_hr=row["avg_price_hr"],
        median_price_hr=row["median_price_hr"],
        ceiling_hr=row["ceiling_hr"],
        floor_hr=row["floor_hr"],
        avg_price_fg=row["avg_price_fg"],
        observation_count=row["observation_count"],
        trade_frequency=row["trade_frequency"],
        last_updated=row["last_updated"],
    )


def get_stat_ranges(
    conn: sqlite3.Connection, item_id: int
) -> list[StatRange]:
    rows = conn.execute(
        "SELECT * FROM item_stat_ranges WHERE item_id = ?", (item_id,)
    ).fetchall()
    return [
        StatRange(
            stat_name=r["stat_name"],
            min_value=r["min_value"],
            max_value=r["max_value"],
            is_variable=bool(r["is_variable"]),
        )
        for r in rows
    ]


# -- Rune rates --


def get_rune_rate(
    conn: sqlite3.Connection, rune_name: str, economy_id: int
) -> float | None:
    """Get rune's value in Ber-equivalents."""
    row = conn.execute(
        "SELECT hr_value FROM rune_rates WHERE rune_name = ? AND economy_id = ?",
        (rune_name, economy_id),
    ).fetchone()
    return row["hr_value"] if row else None


def upsert_rune_rate(
    conn: sqlite3.Connection,
    rune_name: str,
    hr_value: float,
    economy_id: int,
    fg_value: float | None = None,
) -> None:
    conn.execute(
        """INSERT INTO rune_rates (rune_name, hr_value, fg_value, economy_id)
           VALUES (?, ?, ?, ?)
           ON CONFLICT(rune_name, economy_id)
           DO UPDATE SET hr_value=excluded.hr_value, fg_value=excluded.fg_value,
                         updated_at=datetime('now')""",
        (rune_name, hr_value, fg_value, economy_id),
    )


@dataclass
class ScanRecord:
    id: int
    item_id: int | None
    raw_ocr_text: str | None
    recognized_name: str | None
    match_confidence: float | None
    roll_quality: float | None
    valuation_hr: float | None
    economy_id: int | None
    screenshot_hash: str | None
    scanned_at: str | None


def insert_scan_history(
    conn: sqlite3.Connection,
    item_id: int | None,
    raw_ocr_text: str | None,
    recognized_name: str | None,
    match_confidence: float | None,
    roll_quality: float | None,
    valuation_hr: float | None,
    economy_id: int | None,
    screenshot_hash: str | None = None,
) -> int:
    cursor = conn.execute(
        """INSERT INTO scan_history
           (item_id, raw_ocr_text, recognized_name, match_confidence,
            roll_quality, valuation_hr, economy_id, screenshot_hash)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (item_id, raw_ocr_text, recognized_name, match_confidence,
         roll_quality, valuation_hr, economy_id, screenshot_hash),
    )
    conn.commit()
    return cursor.lastrowid or 0


def get_scan_history(
    conn: sqlite3.Connection,
    limit: int = 200,
    since: str | None = None,
) -> list[ScanRecord]:
    """Get scan history, optionally filtered by date."""
    if since:
        rows = conn.execute(
            """SELECT * FROM scan_history
               WHERE scanned_at >= ?
               ORDER BY scanned_at DESC LIMIT ?""",
            (since, limit),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM scan_history ORDER BY scanned_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [
        ScanRecord(
            id=r["id"],
            item_id=r["item_id"],
            raw_ocr_text=r["raw_ocr_text"],
            recognized_name=r["recognized_name"],
            match_confidence=r["match_confidence"],
            roll_quality=r["roll_quality"],
            valuation_hr=r["valuation_hr"],
            economy_id=r["economy_id"],
            screenshot_hash=r["screenshot_hash"],
            scanned_at=r["scanned_at"],
        )
        for r in rows
    ]


def get_economy_id(conn: sqlite3.Connection, name: str) -> int | None:
    row = conn.execute(
        "SELECT id FROM economies WHERE name = ?", (name,)
    ).fetchone()
    return row["id"] if row else None


# -- Price aggregation --


def recompute_price_summary(
    conn: sqlite3.Connection, item_id: int, economy_id: int
) -> None:
    """Recompute price_summary from price_observations."""
    row = conn.execute(
        """
        SELECT
            AVG(price_hr) as avg_hr,
            MAX(price_hr) as max_hr,
            MIN(price_hr) as min_hr,
            AVG(price_fg) as avg_fg,
            COUNT(*) as cnt
        FROM price_observations
        WHERE item_id = ? AND economy_id = ? AND price_hr IS NOT NULL
        """,
        (item_id, economy_id),
    ).fetchone()

    if not row or row["cnt"] == 0:
        return

    # Determine trade frequency based on observation count
    cnt = row["cnt"]
    if cnt >= 20:
        freq = "high"
    elif cnt >= 10:
        freq = "medium"
    elif cnt >= 3:
        freq = "low"
    else:
        freq = "rare"

    # Compute median
    median_row = conn.execute(
        """
        SELECT price_hr FROM price_observations
        WHERE item_id = ? AND economy_id = ? AND price_hr IS NOT NULL
        ORDER BY price_hr
        LIMIT 1 OFFSET ?
        """,
        (item_id, economy_id, cnt // 2),
    ).fetchone()
    median = median_row["price_hr"] if median_row else row["avg_hr"]

    conn.execute(
        """INSERT INTO price_summary
           (item_id, economy_id, avg_price_hr, median_price_hr, ceiling_hr,
            floor_hr, avg_price_fg, observation_count, trade_frequency, last_updated)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now'))
           ON CONFLICT(item_id, economy_id) DO UPDATE SET
               avg_price_hr=excluded.avg_price_hr,
               median_price_hr=excluded.median_price_hr,
               ceiling_hr=excluded.ceiling_hr,
               floor_hr=excluded.floor_hr,
               avg_price_fg=excluded.avg_price_fg,
               observation_count=excluded.observation_count,
               trade_frequency=excluded.trade_frequency,
               last_updated=excluded.last_updated""",
        (item_id, economy_id, row["avg_hr"], median, row["max_hr"],
         row["min_hr"], row["avg_fg"], cnt, freq),
    )
