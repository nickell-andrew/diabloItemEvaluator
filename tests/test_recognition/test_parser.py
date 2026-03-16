"""Tests for item tooltip text parser."""

from __future__ import annotations

from d2eval.recognition.item_model import ItemQuality
from d2eval.recognition.parser import parse_tooltip_text, stats_to_dict


SHAKO_TOOLTIP = """Harlequin Crest
Shako
Defense: 98
+2 to All Skills
+1 to Life per Character Level
+1 to Mana per Character Level
50% Better Chance of Getting Magic Items
Damage Reduced by 10%
+2 to Strength
+2 to Dexterity
+2 to Vitality
+2 to Energy"""

GRIEF_TOOLTIP = """Grief
Phase Blade
35% Increased Attack Speed
340% Enhanced Damage
+400 Damage
20% Deadly Strike
25% Chance of Open Wounds
+1.875 Life per Hit"""

ETHEREAL_ITEM = """Tomb Reaver
Cryptic Axe
Ethereal (Cannot Be Repaired)
+200% Enhanced Damage
+250 to Attack Rating
All Resistances +40
50% Better Chance of Getting Magic Items
Socketed (3)"""


def test_parse_unique_tooltip():
    item = parse_tooltip_text(SHAKO_TOOLTIP, ItemQuality.UNIQUE)
    assert item.name == "Harlequin Crest"
    assert item.base_type == "Shako"
    assert item.quality == ItemQuality.UNIQUE
    assert item.is_ethereal is False
    assert item.socket_count is None

    stat_dict = stats_to_dict(item.stats)
    assert stat_dict.get("All Skills") == 2
    assert stat_dict.get("Magic Find") == 50
    assert stat_dict.get("Damage Reduced by %") == 10
    assert stat_dict.get("Strength") == 2


def test_parse_runeword_tooltip():
    item = parse_tooltip_text(GRIEF_TOOLTIP, ItemQuality.RUNEWORD)
    assert item.name == "Grief"
    assert item.base_type == "Phase Blade"

    stat_dict = stats_to_dict(item.stats)
    assert stat_dict.get("Increased Attack Speed") == 35
    assert stat_dict.get("Enhanced Damage") == 340
    assert stat_dict.get("Deadly Strike") == 20
    assert stat_dict.get("Open Wounds") == 25


def test_parse_ethereal_socketed():
    item = parse_tooltip_text(ETHEREAL_ITEM, ItemQuality.UNIQUE)
    assert item.name == "Tomb Reaver"
    assert item.base_type == "Cryptic Axe"
    assert item.is_ethereal is True
    assert item.socket_count == 3

    stat_dict = stats_to_dict(item.stats)
    assert stat_dict.get("Enhanced Damage") == 200
    assert stat_dict.get("All Resistances") == 40
    assert stat_dict.get("Magic Find") == 50


def test_parse_empty_text():
    item = parse_tooltip_text("", ItemQuality.UNKNOWN)
    assert item.name == ""
    assert item.stats == []


def test_parse_single_line():
    item = parse_tooltip_text("Ber Rune")
    assert item.name == "Ber Rune"
    assert item.base_type is None


def test_stats_to_dict():
    from d2eval.recognition.item_model import RecognizedStat

    stats = [
        RecognizedStat(raw_text="", stat_name="All Skills", value=2),
        RecognizedStat(raw_text="", stat_name="Magic Find", value=50),
        RecognizedStat(raw_text="", stat_name=None, value=10),  # Should be skipped
    ]
    d = stats_to_dict(stats)
    assert d == {"All Skills": 2, "Magic Find": 50}
