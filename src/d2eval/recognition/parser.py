"""Parse raw OCR text into structured item data."""

from __future__ import annotations

import re
from typing import Any

from d2eval.recognition.item_model import ItemQuality, RecognizedItem, RecognizedStat

# Regex patterns for common D2R stat lines
STAT_PATTERNS: list[tuple[str, str]] = [
    # +N to All Skills
    (r"\+(\d+)\s+to\s+All\s+Skills", "All Skills"),
    # +N to [Class] Skill Levels
    (r"\+(\d+)\s+to\s+(\w+)\s+Skill\s+Levels?", "Class Skill Levels"),
    # N% Enhanced Defense
    (r"(\d+)%\s+Enhanced\s+Defense", "Enhanced Defense"),
    # N% Enhanced Damage
    (r"(\d+)%\s+Enhanced\s+Damage", "Enhanced Damage"),
    # +N Defense
    (r"\+(\d+)\s+Defense", "Defense"),
    # +N to Strength/Dexterity/Vitality/Energy (MUST be before generic Skill pattern)
    (r"\+(\d+)\s+to\s+(Strength|Dexterity|Vitality|Energy)", None),
    # +N to Life
    (r"\+(\d+)\s+to\s+Life", "Life"),
    # +N to Mana
    (r"\+(\d+)\s+to\s+Mana", "Mana"),
    # +N to [Skill Name] ([Class] Only) - generic, must be after specific attribute patterns
    (r"\+(\d+)\s+to\s+(.+?)(?:\s+\(.+Only\))?$", "Skill"),
    # +N% to All Resistances / specific resistances
    (r"All\s+Resistances?\s+\+(\d+)", "All Resistances"),
    (r"(\d+)%?\s+to\s+Fire\s+Resistance", "Fire Resistance"),
    (r"(\d+)%?\s+to\s+Cold\s+Resistance", "Cold Resistance"),
    (r"(\d+)%?\s+to\s+Lightning\s+Resistance", "Lightning Resistance"),
    (r"(\d+)%?\s+to\s+Poison\s+Resistance", "Poison Resistance"),
    (r"Fire\s+Resist\s+\+(\d+)%?", "Fire Resistance"),
    (r"Cold\s+Resist\s+\+(\d+)%?", "Cold Resistance"),
    (r"Lightning\s+Resist\s+\+(\d+)%?", "Lightning Resistance"),
    (r"Poison\s+Resist\s+\+(\d+)%?", "Poison Resistance"),
    # N% Better Chance of Getting Magic Items
    (r"(\d+)%\s+Better\s+Chance\s+of\s+Getting\s+Magic\s+Items", "Magic Find"),
    # N% Increased Attack Speed
    (r"(\d+)%\s+Increased\s+Attack\s+Speed", "Increased Attack Speed"),
    # N% Faster Cast Rate
    (r"(\d+)%\s+Faster\s+Cast\s+Rate", "Faster Cast Rate"),
    # N% Faster Run/Walk
    (r"(\d+)%\s+Faster\s+Run/?Walk", "Faster Run/Walk"),
    # N% Faster Hit Recovery
    (r"(\d+)%\s+Faster\s+Hit\s+Recovery", "Faster Hit Recovery"),
    # Damage Reduced by N%
    (r"Damage\s+Reduced\s+by\s+(\d+)%", "Damage Reduced by %"),
    # Magic Damage Reduced by N
    (r"Magic\s+Damage\s+Reduced\s+by\s+(\d+)", "Magic Damage Reduced"),
    # N% Life Stolen per Hit
    (r"(\d+)%\s+Life\s+Stolen\s+per\s+Hit", "Life Stolen per Hit"),
    # N% Mana Stolen per Hit
    (r"(\d+)%\s+Mana\s+Stolen\s+per\s+Hit", "Mana Stolen per Hit"),
    # +N% to Experience Gained
    (r"(\d+)%\s+to\s+Experience\s+Gained", "Experience"),
    # Socketed (N)
    (r"Socketed\s+\((\d+)\)", "Sockets"),
    # N% Chance of Crushing Blow
    (r"(\d+)%\s+Chance\s+of\s+Crushing\s+Blow", "Crushing Blow"),
    # N% Chance of Open Wounds
    (r"(\d+)%\s+Chance\s+of\s+Open\s+Wounds", "Open Wounds"),
    # N% Deadly Strike
    (r"(\d+)%\s+Deadly\s+Strike", "Deadly Strike"),
    # Cannot Be Frozen
    (r"Cannot\s+Be\s+Frozen", "Cannot Be Frozen"),
    # Indestructible
    (r"Indestructible", "Indestructible"),
    # +N Absorb [Element]
    (r"\+(\d+)\s+Absorbs?\s+(Fire|Cold|Lightning)", None),
]

# Common OCR character substitutions from D2R's Exocet font.
# Applied before regex matching to normalize misreadings.
_OCR_CHAR_MAP = str.maketrans({
    "é": "e",
    "è": "e",
    "ê": "e",
    "ë": "e",
    "à": "a",
    "á": "a",
    "ô": "o",
    "ö": "o",
    "@": "O",
    "§": "5",
    "¢": "c",
    "°": "o",
    "«": "",
    "»": "",
})

# Pattern for ethereal detection — tolerates OCR artifacts like J for )
ETHEREAL_PATTERN = re.compile(
    r"Ethereal\s*[\(\[]?\s*Cannot\s+Be\s+Repaired\s*[\)\]J,]?",
    re.IGNORECASE,
)

# Pattern for socket detection — tolerates truncated "Sockete" and OCR artifacts
SOCKET_PATTERN = re.compile(r"Sockete?d?\s*[\(\[](\d+)[\)\]J,]?", re.IGNORECASE)


def _normalize_ocr_text(text: str) -> str:
    """Normalize common OCR character substitutions."""
    return text.translate(_OCR_CHAR_MAP)


def parse_tooltip_text(
    raw_text: str,
    quality: ItemQuality = ItemQuality.UNKNOWN,
) -> RecognizedItem:
    """Parse raw OCR text from a tooltip into a structured RecognizedItem.

    Args:
        raw_text: Full OCR text from the tooltip.
        quality: Item quality detected from text color analysis.

    Returns:
        RecognizedItem with parsed name, stats, and metadata.
    """
    normalized = _normalize_ocr_text(raw_text)
    lines = [line.strip() for line in normalized.split("\n") if line.strip()]
    if not lines:
        return RecognizedItem(raw_text=raw_text, name="", quality=quality)

    # First line is usually the item name
    name = lines[0]

    # For uniques/sets, name might be on first line, base type on second
    base_type = None
    stat_start_idx = 1
    if len(lines) > 1:
        # Check if second line looks like a base type (short, no numbers usually)
        second = lines[1]
        if _looks_like_base_type(second):
            base_type = second
            stat_start_idx = 2

    # Check for ethereal (search normalized text for OCR artifact tolerance)
    is_ethereal = bool(ETHEREAL_PATTERN.search(normalized))

    # Check for sockets (tolerates truncated "Sockete" and bracket substitutions)
    socket_match = SOCKET_PATTERN.search(normalized)
    socket_count = int(socket_match.group(1)) if socket_match else None

    # Parse stat lines
    stats = []
    for line in lines[stat_start_idx:]:
        stat = _parse_stat_line(line)
        if stat:
            stats.append(stat)

    return RecognizedItem(
        raw_text=raw_text,
        name=name,
        base_type=base_type,
        quality=quality,
        is_ethereal=is_ethereal,
        socket_count=socket_count,
        stats=stats,
    )


def _parse_stat_line(line: str) -> RecognizedStat | None:
    """Try to parse a single stat line."""
    for pattern, stat_name in STAT_PATTERNS:
        match = re.search(pattern, line, re.IGNORECASE)
        if match:
            # Extract numeric value from first capture group
            # For boolean stats with no capture group, default to 1
            if not match.lastindex:
                value = 1.0
            else:
                try:
                    value = float(match.group(1))
                except (IndexError, ValueError):
                    value = None

            # For patterns with None stat_name, use second group
            resolved_name = stat_name
            if resolved_name is None and match.lastindex and match.lastindex >= 2:
                resolved_name = match.group(2)

            return RecognizedStat(
                raw_text=line,
                stat_name=resolved_name,
                value=value,
                is_variable=True,
            )

    # Check for "Cannot Be Frozen" and "Indestructible" (no value)
    if re.search(r"Cannot\s+Be\s+Frozen", line, re.IGNORECASE):
        return RecognizedStat(raw_text=line, stat_name="Cannot Be Frozen", value=1)
    if re.search(r"Indestructible", line, re.IGNORECASE):
        return RecognizedStat(raw_text=line, stat_name="Indestructible", value=1)

    return None


def _looks_like_base_type(text: str) -> bool:
    """Heuristic: check if a line looks like a base item type name."""
    # Base types are typically short (1-3 words), no +, no %, no numbers
    if len(text) > 40:
        return False
    if any(c in text for c in ["+", "%", "("]):
        return False
    if re.search(r"\d", text):
        return False
    words = text.split()
    if len(words) > 4:
        return False
    return True


def stats_to_dict(stats: list[RecognizedStat]) -> dict[str, float]:
    """Convert a list of RecognizedStats to a dict for valuation."""
    result = {}
    for stat in stats:
        if stat.stat_name and stat.value is not None:
            result[stat.stat_name] = stat.value
    return result
