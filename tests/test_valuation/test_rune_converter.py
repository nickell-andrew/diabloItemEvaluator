"""Tests for rune conversion logic."""

from __future__ import annotations

from d2eval.db.queries import get_economy_id, upsert_rune_rate
from d2eval.valuation.rune_converter import (
    fg_to_hr,
    hr_to_fg,
    hr_to_rune_string,
    parse_rune_price,
)


def test_hr_to_rune_string():
    assert hr_to_rune_string(0) == "0"
    assert "Ber" in hr_to_rune_string(1.0)
    assert "Ber" in hr_to_rune_string(2.0)
    assert "Ber" in hr_to_rune_string(3.5)


def test_hr_to_rune_string_fractions():
    result = hr_to_rune_string(0.5)
    assert "Lo" in result or "Sur" in result

    result = hr_to_rune_string(0.06)
    assert "Ist" in result


def test_fg_conversion():
    assert fg_to_hr(400, 400) == 1.0
    assert fg_to_hr(200, 400) == 0.5
    assert fg_to_hr(0, 400) == 0.0
    assert fg_to_hr(100, 0) == 0.0

    assert hr_to_fg(1.0, 400) == 400
    assert hr_to_fg(0.5, 400) == 200


def test_parse_rune_price(tmp_db):
    economy_id = get_economy_id(tmp_db, "Ladder SC")
    upsert_rune_rate(tmp_db, "Ber Rune", 1.0, economy_id)
    upsert_rune_rate(tmp_db, "Jah Rune", 1.0, economy_id)
    upsert_rune_rate(tmp_db, "Ist Rune", 0.06, economy_id)
    upsert_rune_rate(tmp_db, "Vex Rune", 0.20, economy_id)
    tmp_db.commit()

    assert parse_rune_price("2 Ber", tmp_db, economy_id) == 2.0
    assert parse_rune_price("Ber", tmp_db, economy_id) == 1.0
    assert parse_rune_price("3x Ist", tmp_db, economy_id) == pytest.approx(0.18)
    assert parse_rune_price("Jah + Ber", tmp_db, economy_id) == 2.0
    assert parse_rune_price("no runes here", tmp_db, economy_id) is None


import pytest
