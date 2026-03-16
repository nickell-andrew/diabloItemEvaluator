"""Evaluate item roll quality by comparing stats to known ranges."""

from __future__ import annotations

import sqlite3

from d2eval.db.queries import get_stat_ranges


def evaluate_rolls(
    item_id: int,
    recognized_stats: dict[str, float],
    conn: sqlite3.Connection,
) -> float:
    """Compute roll quality as a 0.0-1.0 score.

    Compares recognized stat values against the known min/max ranges
    for the item from the database.

    Args:
        item_id: Database ID of the matched item.
        recognized_stats: Dict of stat_name -> observed value from OCR.
        conn: Database connection.

    Returns:
        Average roll quality across all variable stats (0.0 = all min, 1.0 = all max).
        Returns 0.5 if no variable stats can be compared.
    """
    ranges = get_stat_ranges(conn, item_id)
    if not ranges:
        return 0.5

    roll_scores = []
    for stat_range in ranges:
        if not stat_range.is_variable:
            continue
        if stat_range.stat_name not in recognized_stats:
            continue
        if stat_range.min_value is None or stat_range.max_value is None:
            continue
        if stat_range.max_value == stat_range.min_value:
            continue

        value = recognized_stats[stat_range.stat_name]
        score = (value - stat_range.min_value) / (stat_range.max_value - stat_range.min_value)
        roll_scores.append(max(0.0, min(1.0, score)))

    return sum(roll_scores) / len(roll_scores) if roll_scores else 0.5


def roll_quality_label(quality: float) -> str:
    """Convert numeric roll quality to human-readable label."""
    if quality >= 0.95:
        return "Perfect"
    elif quality >= 0.85:
        return "Near Perfect"
    elif quality >= 0.70:
        return "High"
    elif quality >= 0.50:
        return "Average"
    elif quality >= 0.30:
        return "Below Average"
    else:
        return "Low"
