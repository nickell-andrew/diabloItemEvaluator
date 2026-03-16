"""Unique item data extraction from d2data."""

from __future__ import annotations

from typing import Any

from d2eval.gamedata.items import extract_item_properties


def parse_unique_items(
    unique_data: dict[str, Any], base_lookup: dict[str, dict]
) -> list[dict[str, Any]]:
    """Parse uniqueitems.json into structured item records.

    Returns list of dicts ready for DB insertion.
    """
    items = []
    for item in unique_data.values():
        name = item.get("index", "")
        if not name or not item.get("spawnable"):
            continue

        code = item.get("code", "")
        base = base_lookup.get(code, {})
        base_name = item.get("*ItemName", base.get("name", ""))

        props = extract_item_properties(item)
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

        items.append({
            "name": name,
            "base_type": base_name,
            "category": "unique",
            "subcategory": _classify_base(base),
            "quality": _get_quality_tier(base),
            "inv_width": base.get("invwidth", 2),
            "inv_height": base.get("invheight", 2),
            "max_stack": 1,
            "can_be_ethereal": 1,
            "min_sockets": 0,
            "max_sockets": 0,
            "d2data_key": f"unique_{item.get('*ID', '')}",
            "stat_ranges": stat_ranges,
            "lvl_req": item.get("lvl req", 0),
        })

    return items


def _classify_base(base: dict) -> str:
    """Determine subcategory from base item data."""
    if not base:
        return "other"
    # Check by presence of defense (armor) vs damage (weapon)
    if "minac" in base:
        return "armor"
    if "mindam" in base or "min2dam" in base:
        return "weapon"
    return "other"


def _get_quality_tier(base: dict) -> str:
    """Determine normal/exceptional/elite from base codes."""
    if not base:
        return "unknown"
    code = base.get("code", "")
    normcode = base.get("normcode", "")
    ubercode = base.get("ubercode", "")
    ultracode = base.get("ultracode", "")

    if code == ultracode:
        return "elite"
    if code == ubercode:
        return "exceptional"
    if code == normcode:
        return "normal"
    return "unknown"
