"""Diablo-themed dark styling for the overlay."""

from __future__ import annotations

# Color palette inspired by D2R UI
COLORS = {
    "bg": "#1a1a2e",
    "bg_alpha": "rgba(26, 26, 46, 230)",
    "border": "#3d3d5c",
    "gold": "#d4af37",
    "gold_dim": "#a08020",
    "white": "#e0e0e0",
    "gray": "#888888",
    "red": "#ff4444",
    "green": "#44cc44",
    "blue": "#6688ff",
    "orange": "#ff8833",
    "perfect": "#ff55ff",
}

ROLL_COLORS = {
    "Perfect": COLORS["perfect"],
    "Near Perfect": COLORS["orange"],
    "High": COLORS["green"],
    "Average": COLORS["white"],
    "Below Average": COLORS["gray"],
    "Low": COLORS["red"],
}

FREQUENCY_COLORS = {
    "high": COLORS["green"],
    "medium": COLORS["white"],
    "low": COLORS["orange"],
    "rare": COLORS["gold"],
}

OVERLAY_STYLESHEET = f"""
QWidget#overlay {{
    background-color: {COLORS['bg_alpha']};
    border: 1px solid {COLORS['border']};
    border-radius: 6px;
}}

QLabel {{
    color: {COLORS['white']};
    font-family: "Segoe UI", "Noto Sans", sans-serif;
    font-size: 12px;
    padding: 0px;
    background: transparent;
}}

QLabel#item_name {{
    color: {COLORS['gold']};
    font-size: 15px;
    font-weight: bold;
}}

QLabel#base_type {{
    color: {COLORS['gray']};
    font-size: 11px;
}}

QLabel#hr_value {{
    color: {COLORS['gold']};
    font-size: 18px;
    font-weight: bold;
}}

QLabel#rune_value {{
    color: {COLORS['gold_dim']};
    font-size: 12px;
}}

QLabel#section_label {{
    color: {COLORS['gray']};
    font-size: 10px;
    text-transform: uppercase;
}}

QLabel#note {{
    color: {COLORS['gray']};
    font-size: 10px;
    font-style: italic;
}}

QProgressBar {{
    border: 1px solid {COLORS['border']};
    border-radius: 3px;
    background-color: #0d0d1a;
    text-align: center;
    font-size: 10px;
    color: {COLORS['white']};
    max-height: 14px;
}}

QProgressBar::chunk {{
    border-radius: 2px;
}}
"""
