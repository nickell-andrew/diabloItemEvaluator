"""Tests for the valuation engine."""

from __future__ import annotations

from d2eval.db.queries import (
    get_economy_id,
    insert_price_observation,
    recompute_price_summary,
)
from d2eval.valuation.engine import valuate_item


def test_valuate_with_no_price_data(seeded_db):
    result = valuate_item("Harlequin Crest", None, seeded_db, "Ladder SC")
    assert result is not None
    assert result.item_name == "Harlequin Crest"
    assert result.expected_hr is None
    assert "No price data" in result.note


def test_valuate_with_price_data(seeded_db):
    # Get the item id for Harlequin Crest
    row = seeded_db.execute(
        "SELECT id FROM items WHERE name = 'Harlequin Crest'"
    ).fetchone()
    item_id = row["id"]
    economy_id = get_economy_id(seeded_db, "Ladder SC")

    # Add price observations
    for price in [0.5, 0.55, 0.6, 0.5, 0.45, 0.55, 0.5, 0.6, 0.55, 0.5]:
        insert_price_observation(
            seeded_db,
            item_id=item_id,
            economy_id=economy_id,
            source="test",
            price_hr=price,
        )
    seeded_db.commit()
    recompute_price_summary(seeded_db, item_id, economy_id)
    seeded_db.commit()

    result = valuate_item("Harlequin Crest", None, seeded_db, "Ladder SC")
    assert result is not None
    assert result.expected_hr is not None
    assert result.expected_hr > 0
    assert result.quick_sell_hr is not None
    assert result.quick_sell_hr < result.expected_hr
    assert result.trade_frequency == "medium"


def test_valuate_unknown_item(seeded_db):
    result = valuate_item("xyznonexistent", None, seeded_db, "Ladder SC")
    assert result is None


def test_valuate_alias(seeded_db):
    result = valuate_item("shako", None, seeded_db, "Ladder SC")
    assert result is not None
    assert result.item_name == "Harlequin Crest"
