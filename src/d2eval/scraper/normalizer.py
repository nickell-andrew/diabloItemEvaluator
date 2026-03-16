"""Cross-site item name normalization.

Each trade site uses different naming conventions. This module maps
site-specific names to canonical names in our database.
"""

from __future__ import annotations

import re
import sqlite3

from d2eval.db.queries import get_item_by_name, search_items_by_alias, search_items_fts


# Common abbreviations and site-specific name variants
STATIC_ALIASES: dict[str, str] = {
    # Uniques
    "shako": "Harlequin Crest",
    "hcrest": "Harlequin Crest",
    "occy": "The Oculus",
    "occ": "The Oculus",
    "hoz": "Herald of Zakarum",
    "titans": "Titan's Revenge",
    "vmagi": "Skin of the Vipermagi",
    "viper": "Skin of the Vipermagi",
    "vipermagi": "Skin of the Vipermagi",
    "arach": "Arachnid Mesh",
    "arachs": "Arachnid Mesh",
    "maras": "Mara's Kaleidoscope",
    "soj": "Stone of Jordan",
    "bk ring": "Bul-Kathos' Wedding Band",
    "bk": "Bul-Kathos' Wedding Band",
    "anni": "Annihilus",
    "torch": "Hellfire Torch",
    "gheeds": "Gheed's Fortune",
    "dweb": "Death's Web",
    "coa": "Crown of Ages",
    "griffons": "Griffon's Eye",
    "griff": "Griffon's Eye",
    "wf": "Windforce",
    "fathom": "Death's Fathom",
    "dfathom": "Death's Fathom",
    "nightwings": "Nightwing's Veil",
    "travs": "War Traveler",
    "war travs": "War Traveler",
    "sandstorm": "Sandstorm Trek",
    "trek": "Sandstorm Trek",
    "chancies": "Chance Guards",
    "vgaze": "Vampire Gaze",
    "shaft": "Shaftstop",
    "duriels": "Duriel's Shell",
    "jalals": "Jalal's Mane",
    "homunc": "Homunculus",
    "ss": "Stormshield",
    # Runewords
    "hoto": "Heart of the Oak",
    "cta": "Call to Arms",
    "enigma": "Enigma",
    "infinity": "Infinity",
    "grief": "Grief",
    "spirit": "Spirit",
    "coh": "Chains of Honor",
    "fort": "Fortitude",
    "botd": "Breath of the Dying",
    "lw": "Last Wish",
    "last wish": "Last Wish",
    # Set items - Tal Rasha's
    "tal ammy": "Tal Rasha's Adjudication",
    "tal amulet": "Tal Rasha's Adjudication",
    "tal armor": "Tal Rasha's Guardianship",
    "tal helm": "Tal Rasha's Horadric Crest",
    "tal mask": "Tal Rasha's Horadric Crest",
    "tal weapon": "Tal Rasha's Lidless Eye",
    "tal orb": "Tal Rasha's Lidless Eye",
    "tal belt": "Tal Rasha's Fine Spun Cloth",
    "tals set": "Tal Rasha's Wrappings",
}


def normalize_item_name(
    raw_name: str,
    conn: sqlite3.Connection | None = None,
) -> str:
    """Normalize an item name from any trade site to our canonical name.

    Tries in order:
    1. Static alias lookup (fastest)
    2. DB alias lookup
    3. DB exact name match
    4. FTS search for best match
    5. Returns cleaned raw name as fallback
    """
    cleaned = _clean_name(raw_name)
    lower = cleaned.lower()

    # 1. Static aliases
    if lower in STATIC_ALIASES:
        return STATIC_ALIASES[lower]

    if conn is None:
        return cleaned

    # 2. DB alias lookup
    alias_match = search_items_by_alias(conn, cleaned)
    if alias_match:
        return alias_match.name

    # 3. Exact name match
    exact = get_item_by_name(conn, cleaned)
    if exact:
        return exact.name

    # 4. FTS search
    results = search_items_fts(conn, cleaned, limit=1)
    if results:
        return results[0].name

    return cleaned


def _clean_name(name: str) -> str:
    """Clean up a raw item name from a trade site."""
    # Remove common prefixes/suffixes sites add
    name = name.strip()
    # Remove things like "(Ethereal)", "[ETH]", etc.
    name = re.sub(r"\s*\(ethereal\)\s*", "", name, flags=re.IGNORECASE)
    name = re.sub(r"\s*\[eth\]\s*", "", name, flags=re.IGNORECASE)
    # Remove quality indicators some sites add
    name = re.sub(r"\s*\(unique\)\s*", "", name, flags=re.IGNORECASE)
    name = re.sub(r"\s*\(set\)\s*", "", name, flags=re.IGNORECASE)
    name = re.sub(r"\s*\(runeword\)\s*", "", name, flags=re.IGNORECASE)
    # Trim extra whitespace
    name = re.sub(r"\s+", " ", name).strip()
    return name


def detect_ethereal(raw_name: str) -> bool:
    """Check if a listing name indicates an ethereal item."""
    lower = raw_name.lower()
    return bool(
        re.search(r"\beth\b", lower)
        or re.search(r"\bethereal\b", lower)
        or "[eth]" in lower
    )
