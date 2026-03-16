"""Tests for item matching."""

from __future__ import annotations

from d2eval.valuation.matcher import match_item


def test_exact_match(seeded_db):
    result = match_item("Harlequin Crest", seeded_db)
    assert result.item is not None
    assert result.item.name == "Harlequin Crest"
    assert result.confidence == 1.0
    assert result.match_method == "exact"


def test_alias_match(seeded_db):
    result = match_item("shako", seeded_db)
    assert result.item is not None
    assert result.item.name == "Harlequin Crest"
    assert result.match_method == "alias"


def test_fuzzy_match(seeded_db):
    result = match_item("Harlequin", seeded_db)
    assert result.item is not None
    assert result.item.name == "Harlequin Crest"
    assert result.match_method == "fuzzy"


def test_no_match(seeded_db):
    result = match_item("xyznonexistent123", seeded_db)
    assert result.item is None
    assert result.confidence == 0.0


def test_runeword_match(seeded_db):
    result = match_item("Enigma", seeded_db)
    assert result.item is not None
    assert result.item.name == "Enigma"
    assert result.item.category == "runeword"


def test_empty_name(seeded_db):
    result = match_item("", seeded_db)
    assert result.item is None
