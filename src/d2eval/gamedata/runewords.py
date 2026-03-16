"""Runeword data extraction from d2data."""

from __future__ import annotations

from typing import Any

from d2eval.gamedata.items import RUNE_CODES, extract_item_properties


def _extract_runeword_properties(
    rw: dict[str, Any], max_props: int = 7
) -> list[dict[str, Any]]:
    """Extract T1Code1-T1CodeN properties from runeword data."""
    from d2eval.gamedata.items import PROP_NAMES

    props = []
    for i in range(1, max_props + 1):
        code = rw.get(f"T1Code{i}")
        if not code:
            continue
        props.append({
            "code": code,
            "name": PROP_NAMES.get(code, code),
            "min": rw.get(f"T1Min{i}"),
            "max": rw.get(f"T1Max{i}"),
            "par": rw.get(f"T1Param{i}"),
        })
    return props


def parse_runewords(runes_data: dict[str, Any]) -> list[dict[str, Any]]:
    """Parse runes.json for runeword definitions."""
    runewords = []
    for rw in runes_data.values():
        # d2data uses "*Rune Name" for the display name
        name = rw.get("*Rune Name", rw.get("Rune Name", ""))
        if not name or not rw.get("complete"):
            continue

        # Extract which runes are needed
        rune_list = []
        for i in range(1, 7):
            rune_code = rw.get(f"Rune{i}")
            if rune_code:
                rune_name = RUNE_CODES.get(rune_code, rune_code)
                rune_list.append(rune_name)

        # Extract item types this runeword can be made in
        item_types = []
        for i in range(1, 7):
            itype = rw.get(f"itype{i}")
            if itype:
                item_types.append(itype)

        props = _extract_runeword_properties(rw)
        stat_ranges = []
        for p in props:
            min_val = p.get("min") or p.get("par")
            max_val = p.get("max") or p.get("par") or min_val
            is_variable = (min_val != max_val) if min_val is not None and max_val is not None else False
            stat_ranges.append({
                "stat_name": p["name"],
                "min_value": min_val,
                "max_value": max_val,
                "is_variable": is_variable,
            })

        # Runewords can go in various base items, so inv size varies
        # Use 2x3 as default (common armor size)
        runewords.append({
            "name": name,
            "base_type": None,  # varies by base
            "category": "runeword",
            "subcategory": _guess_subcategory(item_types),
            "quality": "elite",  # runewords are typically elite
            "inv_width": 2,
            "inv_height": 3,
            "max_stack": 1,
            "can_be_ethereal": 1,
            "min_sockets": len(rune_list),
            "max_sockets": len(rune_list),
            "d2data_key": f"rw_{name.lower().replace(' ', '_')}",
            "stat_ranges": stat_ranges,
            "runes": rune_list,
            "item_types": item_types,
        })

    return runewords


def parse_runes(misc_data: dict[str, Any]) -> list[dict[str, Any]]:
    """Extract individual rune items from misc.json."""
    runes = []
    for item in misc_data.values():
        if item.get("type") != "rune":
            continue

        code = item.get("code", "")
        name = RUNE_CODES.get(code)
        if not name:
            continue

        runes.append({
            "name": f"{name} Rune",
            "base_type": None,
            "category": "rune",
            "subcategory": "rune",
            "quality": None,
            "inv_width": 1,
            "inv_height": 1,
            "max_stack": 99,
            "can_be_ethereal": 0,
            "min_sockets": 0,
            "max_sockets": 0,
            "d2data_key": f"rune_{code}",
            "rune_code": code,
        })

    return runes


def parse_gems(gems_data: dict[str, Any], misc_data: dict[str, Any]) -> list[dict[str, Any]]:
    """Extract gem items."""
    gems = []
    # Get gem codes from misc data
    gem_codes = {}
    for item in misc_data.values():
        if item.get("type") in ("gem0", "gem1", "gem2", "gem3", "gem4"):
            gem_codes[item.get("code", "")] = item

    for gem in gems_data.values():
        name = gem.get("name", "")
        code = gem.get("code", "")
        if not name:
            continue

        misc_item = gem_codes.get(code, {})
        gems.append({
            "name": name,
            "base_type": None,
            "category": "gem",
            "subcategory": "gem",
            "quality": None,
            "inv_width": 1,
            "inv_height": 1,
            "max_stack": 99,
            "can_be_ethereal": 0,
            "min_sockets": 0,
            "max_sockets": 0,
            "d2data_key": f"gem_{code}",
        })

    return gems


def _guess_subcategory(item_types: list[str]) -> str:
    """Guess runeword subcategory from allowed item types."""
    type_map = {
        "shie": "shield", "ashd": "shield", "head": "shield",
        "tors": "armor", "helm": "helm", "phlm": "helm",
        "swor": "weapon", "axe": "weapon", "mace": "weapon",
        "scep": "weapon", "staf": "weapon", "pole": "weapon",
        "spea": "weapon", "bow": "weapon", "xbow": "weapon",
        "weap": "weapon", "mele": "weapon",
    }
    for itype in item_types:
        if itype in type_map:
            return type_map[itype]
    return "other"
