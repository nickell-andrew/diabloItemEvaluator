"""Configuration loading from TOML files."""

from __future__ import annotations

import sys
from dataclasses import dataclass, field

try:
    import tomllib
except ModuleNotFoundError:
    import tomli as tomllib  # type: ignore[no-redef]
from pathlib import Path
from typing import Any


def _get_config_dir() -> Path:
    if sys.platform == "win32":
        base = Path.home() / "AppData" / "Roaming"
    else:
        base = Path(
            __import__("os").environ.get("XDG_CONFIG_HOME", Path.home() / ".config")
        )
    return base / "d2eval"


def _get_data_dir() -> Path:
    if sys.platform == "win32":
        base = Path.home() / "AppData" / "Roaming"
    else:
        base = Path(
            __import__("os").environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")
        )
    return base / "d2eval"


CONFIG_DIR = _get_config_dir()
DATA_DIR = _get_data_dir()
DB_PATH = DATA_DIR / "d2eval.db"

# Bundled data shipped with the package
PACKAGE_DIR = Path(__file__).resolve().parent
if getattr(sys, "frozen", False):
    # Running as PyInstaller bundle
    PROJECT_ROOT = Path(sys._MEIPASS)  # type: ignore[attr-defined]
    BUNDLED_DATA_DIR = PROJECT_ROOT / "data"
else:
    PROJECT_ROOT = PACKAGE_DIR.parent.parent
    BUNDLED_DATA_DIR = PROJECT_ROOT / "data"


@dataclass
class CaptureConfig:
    fps_idle: float = 5.0
    fps_active: float = 15.0
    monitor: int = 0


@dataclass
class OcrConfig:
    engine: str = "tesseract"
    confidence_threshold: float = 70.0
    tesseract_lang: str = "exocet_blizz"
    tessdata_dir: str = ""


@dataclass
class ScraperConfig:
    refresh_threshold_hours: int = 24
    periodic_refresh_hours: int = 6
    traderie_rps: float = 0.5
    d2trader_rps: float = 0.5
    diablo2io_rps: float = 0.33


@dataclass
class OverlayConfig:
    enabled: bool = True
    hotkey: str = "alt+v"
    opacity: float = 0.9
    position: str = "near_tooltip"


@dataclass
class D2jspConfig:
    fg_per_ber: float = 400.0


@dataclass
class AppConfig:
    economy: str = "Ladder SC"
    log_level: str = "INFO"
    capture: CaptureConfig = field(default_factory=CaptureConfig)
    ocr: OcrConfig = field(default_factory=OcrConfig)
    scraper: ScraperConfig = field(default_factory=ScraperConfig)
    overlay: OverlayConfig = field(default_factory=OverlayConfig)
    d2jsp: D2jspConfig = field(default_factory=D2jspConfig)


def _merge(defaults: dict[str, Any], overrides: dict[str, Any]) -> dict[str, Any]:
    """Deep merge overrides into defaults."""
    result = dict(defaults)
    for key, value in overrides.items():
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = _merge(result[key], value)
        else:
            result[key] = value
    return result


def load_config(config_path: Path | None = None) -> AppConfig:
    """Load config from default TOML, then user TOML overrides."""
    # Load bundled defaults
    default_path = BUNDLED_DATA_DIR / "config.default.toml"
    if default_path.exists():
        with open(default_path, "rb") as f:
            data = tomllib.load(f)
    else:
        data = {}

    # Load user overrides
    user_path = config_path or (CONFIG_DIR / "config.toml")
    if user_path.exists():
        with open(user_path, "rb") as f:
            user_data = tomllib.load(f)
        data = _merge(data, user_data)

    general = data.get("general", {})
    return AppConfig(
        economy=general.get("economy", "Ladder SC"),
        log_level=general.get("log_level", "INFO"),
        capture=CaptureConfig(**data.get("capture", {})),
        ocr=OcrConfig(**data.get("ocr", {})),
        scraper=ScraperConfig(**data.get("scraper", {})),
        overlay=OverlayConfig(**data.get("overlay", {})),
        d2jsp=D2jspConfig(**data.get("d2jsp", {})),
    )
