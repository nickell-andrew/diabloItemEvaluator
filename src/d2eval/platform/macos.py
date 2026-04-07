"""macOS-specific platform code.

D2R does not run on macOS, but this module supports demo mode by
finding an arbitrary window by title (e.g. a browser showing demo
tooltip images).
"""

from __future__ import annotations

import logging
import os
import subprocess
from pathlib import Path

from d2eval.platform.common import PlatformBase, WindowInfo

logger = logging.getLogger(__name__)


class MacOSPlatform(PlatformBase):
    """macOS platform implementation using AppleScript for window detection."""

    def __init__(self, window_title: str | None = None):
        self._override_title = window_title

    def find_d2r_window(self) -> WindowInfo | None:
        if self._override_title:
            return self._find_window_by_title(self._override_title)
        return None  # D2R doesn't run on macOS

    def find_window_by_title(self, title: str) -> WindowInfo | None:
        """Public API for finding any window by title substring."""
        return self._find_window_by_title(title)

    def _find_window_by_title(self, title: str) -> WindowInfo | None:
        """Use AppleScript to find a window by title substring."""
        script = f'''
        tell application "System Events"
            set matchedWindow to missing value
            repeat with proc in (every process whose background only is false)
                repeat with win in (every window of proc)
                    if name of win contains "{title}" then
                        set winPos to position of win
                        set winSize to size of win
                        return (item 1 of winPos as text) & "," & ¬
                               (item 2 of winPos as text) & "," & ¬
                               (item 1 of winSize as text) & "," & ¬
                               (item 2 of winSize as text) & "," & ¬
                               (name of win as text)
                    end if
                end repeat
            end repeat
        end tell
        return "NOT_FOUND"
        '''
        try:
            result = subprocess.run(
                ["osascript", "-e", script],
                capture_output=True, text=True, timeout=5,
            )
            if result.returncode != 0 or "NOT_FOUND" in result.stdout:
                return None

            parts = result.stdout.strip().split(",", 4)
            if len(parts) < 4:
                return None

            return WindowInfo(
                title=parts[4] if len(parts) > 4 else title,
                x=int(parts[0]),
                y=int(parts[1]),
                width=int(parts[2]),
                height=int(parts[3]),
            )
        except (FileNotFoundError, subprocess.TimeoutExpired, ValueError) as e:
            logger.debug("AppleScript window search failed: %s", e)
            return None

    def get_config_dir(self) -> str:
        return str(Path.home() / "Library" / "Application Support" / "d2eval")

    def get_data_dir(self) -> str:
        return str(Path.home() / "Library" / "Application Support" / "d2eval")
