"""Item base data extraction from d2data."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass
class BaseItem:
    """A base item type (armor, weapon, or misc) from d2data."""
    code: str
    name: str
    item_type: str
    inv_width: int
    inv_height: int
    stackable: bool
    max_stack: int
    category: str  # armor, weapon, misc
    min_defense: int | None = None
    max_defense: int | None = None
    level: int = 0
    level_req: int = 0

    @classmethod
    def from_armor(cls, data: dict[str, Any]) -> BaseItem:
        return cls(
            code=data.get("code", ""),
            name=data.get("name", ""),
            item_type=data.get("type", ""),
            inv_width=data.get("invwidth", 2),
            inv_height=data.get("invheight", 2),
            stackable=False,
            max_stack=1,
            category="armor",
            min_defense=data.get("minac"),
            max_defense=data.get("maxac"),
            level=data.get("level", 0),
            level_req=data.get("levelreq", 0),
        )

    @classmethod
    def from_weapon(cls, data: dict[str, Any]) -> BaseItem:
        return cls(
            code=data.get("code", ""),
            name=data.get("name", ""),
            item_type=data.get("type", ""),
            inv_width=data.get("invwidth", 1),
            inv_height=data.get("invheight", 3),
            stackable=bool(data.get("stackable", 0)),
            max_stack=data.get("maxstack", 1) if data.get("stackable") else 1,
            category="weapon",
            level=data.get("level", 0),
            level_req=data.get("levelreq", 0),
        )

    @classmethod
    def from_misc(cls, data: dict[str, Any]) -> BaseItem:
        stackable = bool(data.get("stackable", 0))
        return cls(
            code=data.get("code", ""),
            name=data.get("name", ""),
            item_type=data.get("type", ""),
            inv_width=data.get("invwidth", 1),
            inv_height=data.get("invheight", 1),
            stackable=stackable,
            max_stack=99 if stackable else 1,
            category="misc",
            level=data.get("level", 0),
            level_req=data.get("levelreq", 0),
        )


# Property code to human-readable stat name mapping
PROP_NAMES: dict[str, str] = {
    "allskills": "All Skills",
    "ac%": "Enhanced Defense",
    "dmg%": "Enhanced Damage",
    "str": "Strength",
    "dex": "Dexterity",
    "vit": "Vitality",
    "enr": "Energy",
    "hp": "Life",
    "mana": "Mana",
    "res-all": "All Resistances",
    "res-fire": "Fire Resistance",
    "res-cold": "Cold Resistance",
    "res-ltng": "Lightning Resistance",
    "res-pois": "Poison Resistance",
    "mag%": "Magic Find",
    "gethit-skill": "Chance to Cast When Struck",
    "att-skill": "Chance to Cast on Attack",
    "kill-skill": "Chance to Cast on Kill",
    "hit-skill": "Chance to Cast on Striking",
    "swing1": "Increased Attack Speed",
    "cast1": "Faster Cast Rate",
    "move1": "Faster Run/Walk",
    "block1": "Faster Block Rate",
    "regen-stam": "Stamina Regeneration",
    "red-dmg%": "Damage Reduced by %",
    "red-dmg": "Damage Reduced",
    "red-mag": "Magic Damage Reduced",
    "abs-fire%": "Fire Absorb %",
    "abs-ltng%": "Lightning Absorb %",
    "abs-cold%": "Cold Absorb %",
    "abs-fire": "Fire Absorb",
    "abs-ltng": "Lightning Absorb",
    "abs-cold": "Cold Absorb",
    "openwounds": "Open Wounds",
    "crush": "Crushing Blow",
    "deadly": "Deadly Strike",
    "sock": "Sockets",
    "indestruct": "Indestructible",
    "ethereal": "Ethereal",
    "regen": "Replenish Life",
    "nofreeze": "Cannot Be Frozen",
    "half-freeze": "Half Freeze Duration",
    "gold%": "Extra Gold",
    "manasteal": "Mana Stolen per Hit",
    "lifesteal": "Life Stolen per Hit",
    "light": "Light Radius",
    "thorns": "Attacker Takes Damage",
    "balance1": "Faster Hit Recovery",
    "pierce": "Pierce",
    "hp/lvl": "Life per Level",
    "mana/lvl": "Mana per Level",
    "att/lvl": "Attack Rating per Level",
    "dmg/lvl": "Damage per Level",
    "ac/lvl": "Defense per Level",
    "str/lvl": "Strength per Level",
    "dex/lvl": "Dexterity per Level",
    "vit/lvl": "Vitality per Level",
    "enr/lvl": "Energy per Level",
    "skilltab": "Skill Tab",
    "aura": "Aura When Equipped",
    "charged": "Charged Skill",
    "oskill": "Skill",
    "class-skill": "Class Skill Levels",
}


def extract_item_properties(
    item_data: dict[str, Any], max_props: int = 12
) -> list[dict[str, Any]]:
    """Extract prop1-propN, min/max/par values from a d2data item entry."""
    props = []
    for i in range(1, max_props + 1):
        prop_code = item_data.get(f"prop{i}")
        if not prop_code:
            continue

        prop = {
            "code": prop_code,
            "name": PROP_NAMES.get(prop_code, prop_code),
            "min": item_data.get(f"min{i}"),
            "max": item_data.get(f"max{i}"),
            "par": item_data.get(f"par{i}"),
        }
        props.append(prop)
    return props


# Rune item codes in order (r01=El through r33=Zod)
RUNE_CODES = {
    "r01": "El", "r02": "Eld", "r03": "Tir", "r04": "Nef",
    "r05": "Eth", "r06": "Ith", "r07": "Tal", "r08": "Ral",
    "r09": "Ort", "r10": "Thul", "r11": "Amn", "r12": "Sol",
    "r13": "Shael", "r14": "Dol", "r15": "Hel", "r16": "Io",
    "r17": "Lum", "r18": "Ko", "r19": "Fal", "r20": "Lem",
    "r21": "Pul", "r22": "Um", "r23": "Mal", "r24": "Ist",
    "r25": "Gul", "r26": "Vex", "r27": "Ohm", "r28": "Lo",
    "r29": "Sur", "r30": "Ber", "r31": "Jah", "r32": "Cham",
    "r33": "Zod",
}

# Subcategory detection based on item type codes
ITEM_TYPE_SUBCATEGORIES: dict[str, str] = {
    "helm": "helm", "phlm": "helm", "pelm": "helm",
    "tors": "armor", "cloa": "armor",
    "shie": "shield", "ashd": "shield", "head": "shield",
    "glov": "gloves",
    "boot": "boots",
    "belt": "belt",
    "ring": "ring",
    "amul": "amulet",
    "swor": "weapon", "axe": "weapon", "mace": "weapon",
    "spea": "weapon", "pole": "weapon", "bow": "weapon",
    "xbow": "weapon", "staf": "weapon", "wand": "weapon",
    "scep": "weapon", "knif": "weapon", "jave": "weapon",
    "orb": "weapon", "h2h": "weapon", "h2h2": "weapon",
    "circ": "helm",
    "sc": "charm", "mc": "charm", "gc": "charm",
    "jewl": "jewel",
    "rune": "rune",
    "gem": "gem",
    "misc": "misc",
}


def get_subcategory(item_type: str) -> str:
    """Map a d2data item type code to a subcategory."""
    return ITEM_TYPE_SUBCATEGORIES.get(item_type, "other")
