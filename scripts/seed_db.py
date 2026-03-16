#!/usr/bin/env python3
"""Populate the database from d2data JSON files."""

from __future__ import annotations

import sys
from pathlib import Path

# Add src to path for development
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from d2eval.config import DB_PATH
from d2eval.db.connection import get_connection
from d2eval.db.queries import insert_item, insert_stat_range, insert_alias, upsert_rune_rate, get_economy_id
from d2eval.gamedata.loader import D2Data
from d2eval.gamedata.uniques import parse_unique_items
from d2eval.gamedata.sets import parse_set_items
from d2eval.gamedata.runewords import parse_runewords, parse_runes, parse_gems
from d2eval.gamedata.items import RUNE_CODES

# Default rune rates in Ber-equivalents (Ladder SC, approximate)
DEFAULT_RUNE_RATES = {
    "El Rune": 0.0001, "Eld Rune": 0.0001, "Tir Rune": 0.0001,
    "Nef Rune": 0.0001, "Eth Rune": 0.0001, "Ith Rune": 0.0001,
    "Tal Rune": 0.0001, "Ral Rune": 0.001, "Ort Rune": 0.001,
    "Thul Rune": 0.001, "Amn Rune": 0.001, "Sol Rune": 0.001,
    "Shael Rune": 0.002, "Dol Rune": 0.002, "Hel Rune": 0.003,
    "Io Rune": 0.003, "Lum Rune": 0.005, "Ko Rune": 0.005,
    "Fal Rune": 0.008, "Lem Rune": 0.01, "Pul Rune": 0.015,
    "Um Rune": 0.02, "Mal Rune": 0.04, "Ist Rune": 0.06,
    "Gul Rune": 0.10, "Vex Rune": 0.20, "Ohm Rune": 0.35,
    "Lo Rune": 0.50, "Sur Rune": 0.50, "Ber Rune": 1.00,
    "Jah Rune": 1.00, "Cham Rune": 0.20, "Zod Rune": 0.25,
}

# Common community aliases for popular items
ITEM_ALIASES = {
    "Harlequin Crest": ["shako", "hcrest"],
    "The Oculus": ["occy", "occ"],
    "Herald of Zakarum": ["hoz"],
    "Titan's Revenge": ["titans"],
    "Stormshield": ["ss"],
    "Skin of the Vipermagi": ["vmagi", "viper", "vipermagi"],
    "Tal Rasha's Adjudication": ["tal ammy", "tal amulet"],
    "Tal Rasha's Guardianship": ["tal armor"],
    "Tal Rasha's Horadric Crest": ["tal helm", "tal mask"],
    "Tal Rasha's Lidless Eye": ["tal weapon", "tal orb"],
    "Tal Rasha's Fine Spun Cloth": ["tal belt"],
    "Arachnid Mesh": ["arach", "arachs"],
    "Mara's Kaleidoscope": ["maras"],
    "Stone of Jordan": ["soj"],
    "Bul-Kathos' Wedding Band": ["bk ring", "bk"],
    "Annihilus": ["anni"],
    "Hellfire Torch": ["torch"],
    "Gheed's Fortune": ["gheeds"],
    "Enigma": ["enigma"],
    "Heart of the Oak": ["hoto"],
    "Call to Arms": ["cta"],
    "Infinity": ["infinity"],
    "Grief": ["grief"],
    "Spirit": ["spirit"],
    "Chains of Honor": ["coh"],
    "Fortitude": ["fort"],
    "Bramble": ["bramble"],
    "Last Wish": ["lw", "last wish"],
    "Breath of the Dying": ["botd"],
    "Death's Web": ["dweb"],
    "Crown of Ages": ["coa"],
    "Griffon's Eye": ["griffons", "griff"],
    "Windforce": ["wf"],
    "Death's Fathom": ["fathom", "dfathom"],
    "Nightwing's Veil": ["nightwings"],
    "War Traveler": ["war travs", "travs"],
    "Sandstorm Trek": ["sandstorm", "trek"],
    "Chance Guards": ["chancies"],
    "Magefist": ["magefist"],
    "Vampire Gaze": ["vgaze"],
    "Shaftstop": ["shaft"],
    "Duriel's Shell": ["duriels"],
    "Jalal's Mane": ["jalals"],
    "Ravenlore": ["ravenlore"],
    "Homunculus": ["homunc"],
}


def seed_database(db_path: Path | None = None) -> dict[str, int]:
    """Seed the database with d2data game data. Returns counts per category."""
    path = db_path or DB_PATH
    conn = get_connection(path)
    d2 = D2Data()
    base_lookup = d2.get_base_items_by_code()
    counts: dict[str, int] = {}

    # --- Unique items ---
    uniques = parse_unique_items(d2.unique_items, base_lookup)
    unique_count = 0
    for item in uniques:
        stat_ranges = item.pop("stat_ranges", [])
        item.pop("lvl_req", None)
        item_id = insert_item(conn, **item)
        if item_id:
            for sr in stat_ranges:
                insert_stat_range(conn, item_id, **sr)
            unique_count += 1
    counts["unique"] = unique_count

    # --- Set items ---
    set_items = parse_set_items(d2.set_items, d2.sets, base_lookup)
    set_count = 0
    for item in set_items:
        stat_ranges = item.pop("stat_ranges", [])
        item.pop("set_name", None)
        item_id = insert_item(conn, **item)
        if item_id:
            for sr in stat_ranges:
                insert_stat_range(conn, item_id, **sr)
            set_count += 1
    counts["set"] = set_count

    # --- Runewords ---
    runewords = parse_runewords(d2.runes)
    rw_count = 0
    for item in runewords:
        stat_ranges = item.pop("stat_ranges", [])
        item.pop("runes", None)
        item.pop("item_types", None)
        item_id = insert_item(conn, **item)
        if item_id:
            for sr in stat_ranges:
                insert_stat_range(conn, item_id, **sr)
            rw_count += 1
    counts["runeword"] = rw_count

    # --- Runes ---
    runes = parse_runes(d2.misc)
    rune_count = 0
    for item in runes:
        item.pop("rune_code", None)
        item_id = insert_item(conn, **item)
        if item_id:
            rune_count += 1
    counts["rune"] = rune_count

    # --- Gems ---
    gems = parse_gems(d2.gems, d2.misc)
    gem_count = 0
    for item in gems:
        item_id = insert_item(conn, **item)
        if item_id:
            gem_count += 1
    counts["gem"] = gem_count

    conn.commit()

    # --- Aliases ---
    alias_count = 0
    for item_name, aliases in ITEM_ALIASES.items():
        row = conn.execute(
            "SELECT id FROM items WHERE name = ?", (item_name,)
        ).fetchone()
        if row:
            for alias in aliases:
                insert_alias(conn, row["id"], alias, source="seed")
                alias_count += 1
    counts["alias"] = alias_count

    # --- Default rune rates ---
    economy_id = get_economy_id(conn, "Ladder SC")
    if economy_id:
        for rune_name, hr_value in DEFAULT_RUNE_RATES.items():
            upsert_rune_rate(conn, rune_name, hr_value, economy_id)
        counts["rune_rates"] = len(DEFAULT_RUNE_RATES)

    conn.commit()
    conn.close()

    return counts


def main():
    print("Seeding D2R item database...")
    counts = seed_database()
    print(f"Seeded database at {DB_PATH}")
    for category, count in counts.items():
        print(f"  {category}: {count}")
    print("Done!")


if __name__ == "__main__":
    main()
