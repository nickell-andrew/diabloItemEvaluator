"""Core valuation engine - ties matching, roll evaluation, and pricing together."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass

from d2eval.db.queries import (
    ItemRecord,
    PriceSummaryRecord,
    get_item_by_id,
    get_price_summary,
    get_economy_id,
)
from d2eval.valuation.matcher import MatchResult, match_item
from d2eval.valuation.portability import portability_score
from d2eval.valuation.roll_evaluator import evaluate_rolls, roll_quality_label
from d2eval.valuation.rune_converter import hr_to_rune_string


@dataclass
class Valuation:
    item_name: str
    category: str
    base_type: str | None
    match_confidence: float
    roll_quality: float
    roll_label: str
    expected_hr: float | None
    suggested_price_hr: float | None
    quick_sell_hr: float | None
    ceiling_hr: float | None
    expected_runes: str
    quick_sell_runes: str
    trade_frequency: str | None
    portability: str
    economy: str
    observation_count: int
    note: str


def valuate_item(
    recognized_name: str,
    recognized_stats: dict[str, float] | None,
    conn: sqlite3.Connection,
    economy: str = "Ladder SC",
) -> Valuation | None:
    """Perform a full valuation of a recognized item.

    Args:
        recognized_name: Item name from OCR or manual input.
        recognized_stats: Dict of stat_name -> observed value (from OCR). Can be None.
        conn: Database connection.
        economy: Economy name (e.g., "Ladder SC").

    Returns:
        Valuation result, or None if item can't be matched.
    """
    # Match item
    match = match_item(recognized_name, conn, recognized_stats)
    if not match.item:
        return None

    item = match.item
    economy_id = get_economy_id(conn, economy)
    if not economy_id:
        return None

    # Evaluate roll quality
    roll_quality = 0.5
    if recognized_stats:
        roll_quality = evaluate_rolls(item.id, recognized_stats, conn)

    # Get price data
    summary = get_price_summary(conn, item.id, economy_id)

    # Compute valuation
    expected_hr = None
    suggested_hr = None
    quick_sell_hr = None
    ceiling_hr = None
    note = ""

    if summary and summary.observation_count >= 3:
        roll_mult = _compute_roll_multiplier(roll_quality, summary)
        expected_hr = round((summary.avg_price_hr or 0) * roll_mult, 3)
        suggested_hr = round(expected_hr * 1.05, 3)
        quick_sell_hr = round(expected_hr * 0.80, 3)
        ceiling_hr = round((summary.ceiling_hr or 0) * roll_mult, 3)
        note = "Based on market data"
    elif summary:
        expected_hr = summary.avg_price_hr
        note = f"Limited data ({summary.observation_count} observations)"
    else:
        note = "No price data available"

    return Valuation(
        item_name=item.name,
        category=item.category,
        base_type=item.base_type,
        match_confidence=match.confidence,
        roll_quality=roll_quality,
        roll_label=roll_quality_label(roll_quality),
        expected_hr=expected_hr,
        suggested_price_hr=suggested_hr,
        quick_sell_hr=quick_sell_hr,
        ceiling_hr=ceiling_hr,
        expected_runes=hr_to_rune_string(expected_hr or 0),
        quick_sell_runes=hr_to_rune_string(quick_sell_hr or 0),
        trade_frequency=summary.trade_frequency if summary else None,
        portability=portability_score(item),
        economy=economy,
        observation_count=summary.observation_count if summary else 0,
        note=note,
    )


def _compute_roll_multiplier(
    roll_quality: float, summary: PriceSummaryRecord
) -> float:
    """Compute price multiplier based on roll quality.

    Items with high price variance (ceiling >> floor) are more sensitive
    to roll quality. A perfect roll commands a premium.
    """
    if not summary.ceiling_hr or not summary.floor_hr or summary.floor_hr <= 0:
        # Low variance: modest adjustment
        return 0.7 + 0.3 * (roll_quality ** 2)

    variance_ratio = summary.ceiling_hr / summary.floor_hr
    if variance_ratio > 3.0:
        # High variance item (e.g., BK ring, rare jewels)
        return 0.5 + 0.5 * (roll_quality ** 1.5)
    else:
        # Low variance item (e.g., Shako - mostly fixed stats)
        return 0.7 + 0.3 * (roll_quality ** 2)
