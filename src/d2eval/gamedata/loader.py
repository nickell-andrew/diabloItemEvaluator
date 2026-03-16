"""Load blizzhackers/d2data JSON files into structured data."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from d2eval.config import BUNDLED_DATA_DIR

D2DATA_DIR = BUNDLED_DATA_DIR / "d2data"


def load_json(filename: str) -> dict[str, Any]:
    """Load a d2data JSON file. Returns dict keyed by numeric string IDs."""
    path = D2DATA_DIR / filename
    with open(path) as f:
        return json.load(f)


def _build_code_lookup(data: dict[str, Any]) -> dict[str, dict]:
    """Build a lookup from item 'code' to item data."""
    return {item["code"]: item for item in data.values() if "code" in item}


class D2Data:
    """Central accessor for all d2data game files."""

    def __init__(self, data_dir: Path | None = None):
        self._dir = data_dir or D2DATA_DIR
        self._cache: dict[str, Any] = {}

    def _load(self, filename: str) -> dict[str, Any]:
        if filename not in self._cache:
            path = self._dir / filename
            with open(path) as f:
                self._cache[filename] = json.load(f)
        return self._cache[filename]

    @property
    def unique_items(self) -> dict[str, Any]:
        return self._load("uniqueitems.json")

    @property
    def set_items(self) -> dict[str, Any]:
        return self._load("setitems.json")

    @property
    def sets(self) -> dict[str, Any]:
        return self._load("sets.json")

    @property
    def runes(self) -> dict[str, Any]:
        return self._load("runes.json")

    @property
    def armor(self) -> dict[str, Any]:
        return self._load("armor.json")

    @property
    def weapons(self) -> dict[str, Any]:
        return self._load("weapons.json")

    @property
    def misc(self) -> dict[str, Any]:
        return self._load("misc.json")

    @property
    def gems(self) -> dict[str, Any]:
        return self._load("gems.json")

    @property
    def item_types(self) -> dict[str, Any]:
        return self._load("itemtypes.json")

    @property
    def item_stat_cost(self) -> dict[str, Any]:
        return self._load("itemstatcost.json")

    @property
    def magic_prefix(self) -> dict[str, Any]:
        return self._load("magicprefix.json")

    @property
    def magic_suffix(self) -> dict[str, Any]:
        return self._load("magicsuffix.json")

    def get_base_item(self, code: str) -> dict | None:
        """Look up a base item by its code across armor, weapons, misc."""
        for source in [self.armor, self.weapons, self.misc]:
            lookup = _build_code_lookup(source)
            if code in lookup:
                return lookup[code]
        return None

    def get_base_items_by_code(self) -> dict[str, dict]:
        """Build a unified code -> item lookup across all base item types."""
        result: dict[str, dict] = {}
        for source in [self.armor, self.weapons, self.misc]:
            result.update(_build_code_lookup(source))
        return result
