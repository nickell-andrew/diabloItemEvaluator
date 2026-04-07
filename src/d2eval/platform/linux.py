"""Linux-specific platform code."""

from __future__ import annotations

import logging
import os
import subprocess
from pathlib import Path

from d2eval.platform.common import PlatformBase, WindowInfo

logger = logging.getLogger(__name__)

# Window title patterns for D2R (may run under Wine/Proton)
D2R_WINDOW_TITLES = [
    "Diablo II: Resurrected",
    "Diablo II Resurrected",
    "D2R.exe",
]


class LinuxPlatform(PlatformBase):
    """Linux platform implementation using xdotool/wmctrl."""

    def __init__(self, window_title: str | None = None):
        self._override_title = window_title

    def find_d2r_window(self) -> WindowInfo | None:
        titles = [self._override_title] if self._override_title else D2R_WINDOW_TITLES

        # Try xdotool first (most common)
        for title in titles:
            window = self._find_with_xdotool(title)
            if window:
                return window

        # Fallback: try wmctrl
        for title in titles:
            window = self._find_with_wmctrl(title)
            if window:
                return window

        return None

    def _find_with_xdotool(self, title: str) -> WindowInfo | None:
        try:
            result = subprocess.run(
                ["xdotool", "search", "--name", title],
                capture_output=True, text=True, timeout=5,
            )
            if result.returncode != 0 or not result.stdout.strip():
                return None

            wid = int(result.stdout.strip().split("\n")[0])

            # Get window geometry
            geo_result = subprocess.run(
                ["xdotool", "getwindowgeometry", "--shell", str(wid)],
                capture_output=True, text=True, timeout=5,
            )
            if geo_result.returncode != 0:
                return None

            geo = {}
            for line in geo_result.stdout.strip().split("\n"):
                if "=" in line:
                    key, val = line.split("=", 1)
                    geo[key] = int(val)

            return WindowInfo(
                title=title,
                x=geo.get("X", 0),
                y=geo.get("Y", 0),
                width=geo.get("WIDTH", 1920),
                height=geo.get("HEIGHT", 1080),
                handle=wid,
            )
        except (FileNotFoundError, subprocess.TimeoutExpired, ValueError) as e:
            logger.debug("xdotool search failed: %s", e)
            return None

    def _find_with_wmctrl(self, title: str) -> WindowInfo | None:
        try:
            result = subprocess.run(
                ["wmctrl", "-lG"],
                capture_output=True, text=True, timeout=5,
            )
            if result.returncode != 0:
                return None

            for line in result.stdout.strip().split("\n"):
                if title.lower() in line.lower():
                    parts = line.split()
                    if len(parts) >= 8:
                        return WindowInfo(
                            title=title,
                            x=int(parts[2]),
                            y=int(parts[3]),
                            width=int(parts[4]),
                            height=int(parts[5]),
                            handle=int(parts[0], 16),
                        )
        except (FileNotFoundError, subprocess.TimeoutExpired, ValueError) as e:
            logger.debug("wmctrl search failed: %s", e)
        return None

    def get_config_dir(self) -> str:
        base = os.environ.get("XDG_CONFIG_HOME", str(Path.home() / ".config"))
        return str(Path(base) / "d2eval")

    def get_data_dir(self) -> str:
        base = os.environ.get("XDG_DATA_HOME", str(Path.home() / ".local" / "share"))
        return str(Path(base) / "d2eval")
