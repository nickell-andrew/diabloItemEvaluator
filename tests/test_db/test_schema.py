"""Tests for database schema and connection."""

from __future__ import annotations

from d2eval.db.queries import (
    get_economy_id,
    insert_item,
    get_item_by_name,
    search_items_fts,
    insert_alias,
    search_items_by_alias,
    insert_stat_range,
    get_stat_ranges,
    insert_price_observation,
    recompute_price_summary,
    get_price_summary,
    upsert_rune_rate,
    get_rune_rate,
)


def test_connection_wal_mode(tmp_db):
    mode = tmp_db.execute("PRAGMA journal_mode").fetchone()[0]
    assert mode == "wal"


def test_economies_seeded(tmp_db):
    rows = tmp_db.execute("SELECT name FROM economies ORDER BY id").fetchall()
    names = [r["name"] for r in rows]
    assert "Ladder SC" in names
    assert "Ladder HC" in names


def test_insert_and_retrieve_item(tmp_db):
    item_id = insert_item(
        tmp_db,
        name="Test Item",
        category="unique",
        base_type="Shako",
        inv_width=2,
        inv_height=2,
    )
    tmp_db.commit()
    assert item_id > 0

    item = get_item_by_name(tmp_db, "Test Item")
    assert item is not None
    assert item.name == "Test Item"
    assert item.category == "unique"
    assert item.base_type == "Shako"


def test_fts_search(tmp_db):
    insert_item(tmp_db, name="Harlequin Crest", category="unique", base_type="Shako")
    insert_item(tmp_db, name="Crown of Ages", category="unique", base_type="Corona")
    tmp_db.commit()

    results = search_items_fts(tmp_db, "Harlequin")
    assert len(results) >= 1
    assert results[0].name == "Harlequin Crest"


def test_alias_lookup(tmp_db):
    item_id = insert_item(tmp_db, name="Harlequin Crest", category="unique")
    tmp_db.commit()
    insert_alias(tmp_db, item_id, "shako")
    tmp_db.commit()

    result = search_items_by_alias(tmp_db, "shako")
    assert result is not None
    assert result.name == "Harlequin Crest"


def test_stat_ranges(tmp_db):
    item_id = insert_item(tmp_db, name="Test Unique", category="unique")
    tmp_db.commit()

    insert_stat_range(tmp_db, item_id, "Enhanced Defense", 100, 200, is_variable=True)
    insert_stat_range(tmp_db, item_id, "All Skills", 2, 2, is_variable=False)
    tmp_db.commit()

    ranges = get_stat_ranges(tmp_db, item_id)
    assert len(ranges) == 2

    ed = next(r for r in ranges if r.stat_name == "Enhanced Defense")
    assert ed.min_value == 100
    assert ed.max_value == 200
    assert ed.is_variable is True


def test_price_observation_and_summary(tmp_db):
    item_id = insert_item(tmp_db, name="Price Test", category="unique")
    tmp_db.commit()
    economy_id = get_economy_id(tmp_db, "Ladder SC")

    # Insert several price observations
    for price in [0.5, 0.6, 0.55, 0.7, 0.45]:
        insert_price_observation(
            tmp_db,
            item_id=item_id,
            economy_id=economy_id,
            source="test",
            price_hr=price,
        )
    tmp_db.commit()

    recompute_price_summary(tmp_db, item_id, economy_id)
    tmp_db.commit()

    summary = get_price_summary(tmp_db, item_id, economy_id)
    assert summary is not None
    assert summary.observation_count == 5
    assert 0.45 <= summary.avg_price_hr <= 0.70
    assert summary.ceiling_hr == 0.7
    assert summary.floor_hr == 0.45
    assert summary.trade_frequency == "low"


def test_rune_rates(tmp_db):
    economy_id = get_economy_id(tmp_db, "Ladder SC")
    upsert_rune_rate(tmp_db, "Ber Rune", 1.0, economy_id)
    upsert_rune_rate(tmp_db, "Ist Rune", 0.06, economy_id)
    tmp_db.commit()

    assert get_rune_rate(tmp_db, "Ber Rune", economy_id) == 1.0
    assert get_rune_rate(tmp_db, "Ist Rune", economy_id) == 0.06
    assert get_rune_rate(tmp_db, "Nonexistent", economy_id) is None
