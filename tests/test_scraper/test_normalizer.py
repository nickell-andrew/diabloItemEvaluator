"""Tests for item name normalizer."""

from __future__ import annotations

from d2eval.scraper.normalizer import (
    normalize_item_name,
    detect_ethereal,
    _clean_name,
)


def test_static_aliases():
    assert normalize_item_name("shako") == "Harlequin Crest"
    assert normalize_item_name("hoto") == "Heart of the Oak"
    assert normalize_item_name("cta") == "Call to Arms"
    assert normalize_item_name("soj") == "Stone of Jordan"
    assert normalize_item_name("arach") == "Arachnid Mesh"


def test_static_aliases_case_insensitive():
    assert normalize_item_name("SHAKO") == "Harlequin Crest"
    assert normalize_item_name("Shako") == "Harlequin Crest"


def test_db_alias_lookup(seeded_db):
    assert normalize_item_name("shako", seeded_db) == "Harlequin Crest"
    assert normalize_item_name("hoto", seeded_db) == "Heart of the Oak"


def test_db_exact_match(seeded_db):
    assert normalize_item_name("Harlequin Crest", seeded_db) == "Harlequin Crest"
    assert normalize_item_name("Enigma", seeded_db) == "Enigma"


def test_db_fts_fallback(seeded_db):
    # Should find via FTS even if not an exact match or alias
    result = normalize_item_name("Harlequin", seeded_db)
    assert result == "Harlequin Crest"


def test_clean_name():
    assert _clean_name("Shako (Ethereal)") == "Shako"
    assert _clean_name("Shako [ETH]") == "Shako"
    assert _clean_name("Shako (Unique)") == "Shako"
    assert _clean_name("  Extra   Spaces  ") == "Extra Spaces"


def test_detect_ethereal():
    assert detect_ethereal("Shako (Ethereal)") is True
    assert detect_ethereal("Eth Bugged Armor") is True
    assert detect_ethereal("[ETH] Crown of Ages") is True
    assert detect_ethereal("Harlequin Crest") is False
    assert detect_ethereal("Eth Rune") is True  # edge case - "Eth" is also a rune name
