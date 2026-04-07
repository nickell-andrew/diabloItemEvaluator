"""Dataclasses for recognized items from screen capture."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class ItemQuality(Enum):
    """D2R item quality, determined by tooltip text color."""
    NORMAL = "normal"       # White text
    MAGIC = "magic"         # Blue text
    RARE = "rare"           # Yellow text
    SET = "set"             # Green text
    UNIQUE = "unique"       # Gold/tan text
    RUNEWORD = "runeword"   # Gold text on grey name
    CRAFT = "craft"         # Orange text
    UNKNOWN = "unknown"


# HSV color ranges for D2R tooltip text quality detection.
# Ranges are intentionally wide to handle JPEG compression artifacts and
# font anti-aliasing which reduce saturation of colored text.
# Format: (H_min, S_min, V_min), (H_max, S_max, V_max)
QUALITY_HSV_RANGES = {
    ItemQuality.UNIQUE: ((15, 30, 120), (35, 255, 255)),     # Gold/tan
    ItemQuality.SET: ((35, 40, 80), (85, 255, 255)),         # Green
    ItemQuality.RARE: ((20, 40, 150), (35, 255, 255)),       # Yellow
    ItemQuality.MAGIC: ((100, 40, 100), (130, 255, 255)),    # Blue
    ItemQuality.CRAFT: ((8, 80, 120), (15, 255, 255)),        # Orange
    ItemQuality.NORMAL: ((0, 0, 170), (180, 30, 255)),       # White/grey
}

# All D2R tooltip text colors for detection (superset of QUALITY_HSV_RANGES).
# Includes non-quality colors like red (unmet requirements) and gray (UI hints).
D2R_TEXT_HSV_RANGES: list[tuple[tuple[int, int, int], tuple[int, int, int]]] = [
    ((15, 80, 150), (35, 255, 255)),      # Gold/unique names & stat values
    ((35, 60, 80), (85, 255, 255)),       # Green/set item names
    ((100, 60, 120), (130, 255, 255)),    # Blue/magic item names
    ((20, 60, 180), (35, 255, 255)),      # Yellow/rare item names
    ((8, 100, 150), (20, 255, 255)),      # Orange/craft item names
    ((0, 0, 170), (180, 30, 255)),        # White/normal text & descriptions
    ((0, 120, 100), (10, 255, 255)),      # Red/unmet requirements (low hue)
    ((170, 120, 100), (180, 255, 255)),   # Red/unmet requirements (high hue wrap)
    ((0, 0, 100), (180, 30, 170)),        # Gray/"Hold Shift to Compare", socket info
]


@dataclass
class RecognizedStat:
    """A single stat line parsed from an item tooltip."""
    raw_text: str
    stat_name: str | None = None
    value: float | None = None
    is_variable: bool = False


@dataclass
class RecognizedItem:
    """An item recognized from a D2R tooltip screenshot."""
    raw_text: str                       # Full OCR text
    name: str                           # Parsed item name (first line)
    base_type: str | None = None        # Base item type (e.g., "Shako", "Phase Blade")
    quality: ItemQuality = ItemQuality.UNKNOWN
    is_ethereal: bool = False
    socket_count: int | None = None
    stats: list[RecognizedStat] = field(default_factory=list)
    confidence: float = 0.0            # OCR confidence 0-100
    bbox: tuple[int, int, int, int] | None = None  # (x, y, w, h) on screen


@dataclass
class TooltipRegion:
    """A detected tooltip region in a screen frame."""
    x: int
    y: int
    width: int
    height: int
    image_hash: int = 0  # dHash for deduplication

    @property
    def bbox(self) -> tuple[int, int, int, int]:
        return (self.x, self.y, self.width, self.height)

    @property
    def area(self) -> int:
        return self.width * self.height
