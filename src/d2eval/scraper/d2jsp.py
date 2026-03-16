"""d2jsp Forum Gold manual entry and conversion.

d2jsp has no public API and scraping is not appropriate.
This module provides tools for manual fg price entry and fg-to-HR conversion.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass

from d2eval.db.queries import (
    get_economy_id,
    insert_price_observation,
    recompute_price_summary,
    get_item_by_name,
)
from d2eval.valuation.rune_converter import fg_to_hr


@dataclass
class FgPriceEntry:
    """A manually-entered Forum Gold price."""
    item_name: str
    fg_amount: float
    is_ethereal: bool = False
    roll_quality: float | None = None
    notes: str = ""


def add_fg_price(
    conn: sqlite3.Connection,
    entry: FgPriceEntry,
    economy: str = "Ladder SC",
    fg_per_ber: float = 400.0,
) -> int | None:
    """Add a manually-entered Forum Gold price to the database.

    Converts fg to HR using the provided fg_per_ber rate.

    Returns:
        The price_observation ID, or None if item not found.
    """
    item = get_item_by_name(conn, entry.item_name)
    if not item:
        return None

    economy_id = get_economy_id(conn, economy)
    if not economy_id:
        return None

    hr_value = fg_to_hr(entry.fg_amount, fg_per_ber)

    obs_id = insert_price_observation(
        conn,
        item_id=item.id,
        economy_id=economy_id,
        source="d2jsp_manual",
        price_hr=hr_value,
        price_fg=entry.fg_amount,
        price_raw=f"{entry.fg_amount} fg",
        roll_quality=entry.roll_quality,
        is_ethereal=int(entry.is_ethereal),
    )
    recompute_price_summary(conn, item.id, economy_id)
    conn.commit()
    return obs_id


def bulk_add_fg_prices(
    conn: sqlite3.Connection,
    entries: list[FgPriceEntry],
    economy: str = "Ladder SC",
    fg_per_ber: float = 400.0,
) -> int:
    """Add multiple fg prices at once. Returns count of successfully added."""
    count = 0
    for entry in entries:
        if add_fg_price(conn, entry, economy, fg_per_ber):
            count += 1
    return count
