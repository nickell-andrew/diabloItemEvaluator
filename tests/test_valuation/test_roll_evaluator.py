"""Tests for roll evaluation."""

from __future__ import annotations

from d2eval.db.queries import insert_item, insert_stat_range
from d2eval.valuation.roll_evaluator import evaluate_rolls, roll_quality_label


def test_evaluate_perfect_rolls(tmp_db):
    item_id = insert_item(tmp_db, name="Test", category="unique")
    tmp_db.commit()
    insert_stat_range(tmp_db, item_id, "Enhanced Defense", 100, 200, is_variable=True)
    insert_stat_range(tmp_db, item_id, "Magic Find", 30, 50, is_variable=True)
    tmp_db.commit()

    quality = evaluate_rolls(item_id, {"Enhanced Defense": 200, "Magic Find": 50}, tmp_db)
    assert quality == 1.0


def test_evaluate_min_rolls(tmp_db):
    item_id = insert_item(tmp_db, name="Test", category="unique")
    tmp_db.commit()
    insert_stat_range(tmp_db, item_id, "Enhanced Defense", 100, 200, is_variable=True)
    tmp_db.commit()

    quality = evaluate_rolls(item_id, {"Enhanced Defense": 100}, tmp_db)
    assert quality == 0.0


def test_evaluate_mid_rolls(tmp_db):
    item_id = insert_item(tmp_db, name="Test", category="unique")
    tmp_db.commit()
    insert_stat_range(tmp_db, item_id, "Enhanced Defense", 100, 200, is_variable=True)
    tmp_db.commit()

    quality = evaluate_rolls(item_id, {"Enhanced Defense": 150}, tmp_db)
    assert quality == 0.5


def test_evaluate_no_matching_stats(tmp_db):
    item_id = insert_item(tmp_db, name="Test", category="unique")
    tmp_db.commit()
    insert_stat_range(tmp_db, item_id, "Enhanced Defense", 100, 200, is_variable=True)
    tmp_db.commit()

    quality = evaluate_rolls(item_id, {"Unrelated Stat": 50}, tmp_db)
    assert quality == 0.5  # Default when no stats match


def test_roll_quality_labels():
    assert roll_quality_label(1.0) == "Perfect"
    assert roll_quality_label(0.95) == "Perfect"
    assert roll_quality_label(0.90) == "Near Perfect"
    assert roll_quality_label(0.75) == "High"
    assert roll_quality_label(0.50) == "Average"
    assert roll_quality_label(0.35) == "Below Average"
    assert roll_quality_label(0.10) == "Low"
