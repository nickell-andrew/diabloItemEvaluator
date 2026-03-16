"""Rune and Forum Gold to High Rune conversion logic."""

from __future__ import annotations

import re
import sqlite3

from d2eval.db.queries import get_rune_rate

# Recognized rune names (case-insensitive matching)
RUNE_NAMES = {
    "el", "eld", "tir", "nef", "eth", "ith", "tal", "ral", "ort", "thul",
    "amn", "sol", "shael", "dol", "hel", "io", "lum", "ko", "fal", "lem",
    "pul", "um", "mal", "ist", "gul", "vex", "ohm", "lo", "sur", "ber",
    "jah", "cham", "zod",
}

# Pattern: "2 Ber", "1.5 Jah", "Ist", "3x Ist", etc.
_PRICE_PATTERN = re.compile(
    r"(\d*\.?\d*)\s*x?\s*(" + "|".join(RUNE_NAMES) + r")\b",
    re.IGNORECASE,
)


def parse_rune_price(
    price_str: str,
    conn: sqlite3.Connection,
    economy_id: int,
) -> float | None:
    """Parse a rune-denominated price string into Ber-equivalent HR value.

    Examples:
        "2 Ber" -> 2.0
        "Jah + Ber" -> 2.0
        "3x Ist" -> 0.18
        "Vex" -> 0.20
    """
    matches = _PRICE_PATTERN.findall(price_str)
    if not matches:
        return None

    total = 0.0
    for count_str, rune_name in matches:
        count = float(count_str) if count_str else 1.0
        rune_full = f"{rune_name.capitalize()} Rune"
        rate = get_rune_rate(conn, rune_full, economy_id)
        if rate is not None:
            total += count * rate
        else:
            return None  # Unknown rune rate

    return total


def fg_to_hr(fg_amount: float, fg_per_ber: float) -> float:
    """Convert Forum Gold to Ber-equivalent HR value."""
    if fg_per_ber <= 0:
        return 0.0
    return fg_amount / fg_per_ber


def hr_to_fg(hr_amount: float, fg_per_ber: float) -> float:
    """Convert Ber-equivalent HR value to Forum Gold."""
    return hr_amount * fg_per_ber


def hr_to_rune_string(hr_value: float) -> str:
    """Convert HR value to a human-readable rune denomination.

    Examples:
        2.5 -> "2 Ber + Lo"
        0.06 -> "Ist"
        0.5 -> "Lo"
        3.0 -> "3 Ber"
    """
    if hr_value <= 0:
        return "0"

    # Rune denominations in descending order of value
    denominations = [
        ("Ber", 1.0),
        ("Jah", 1.0),
        ("Lo", 0.50),
        ("Sur", 0.50),
        ("Ohm", 0.35),
        ("Vex", 0.20),
        ("Gul", 0.10),
        ("Ist", 0.06),
        ("Mal", 0.04),
        ("Um", 0.02),
        ("Pul", 0.015),
    ]

    # Prefer Ber as the main unit
    remaining = hr_value
    parts = []

    # How many whole Ber?
    if remaining >= 1.0:
        ber_count = int(remaining)
        remaining -= ber_count
        if ber_count == 1:
            parts.append("Ber")
        else:
            parts.append(f"{ber_count} Ber")

    # Find the best remaining rune
    if remaining >= 0.01:
        best_rune = None
        best_diff = float("inf")
        for rune_name, value in denominations[2:]:  # Skip Ber and Jah
            diff = abs(remaining - value)
            if diff < best_diff:
                best_diff = diff
                best_rune = rune_name
        if best_rune:
            parts.append(best_rune)

    return " + ".join(parts) if parts else "< Pul"
