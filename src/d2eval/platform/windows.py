"""Windows-specific platform code."""

from __future__ import annotations

import logging
from pathlib import Path

from d2eval.platform.common import PlatformBase, WindowInfo

logger = logging.getLogger(__name__)

# Window title patterns for D2R
D2R_WINDOW_TITLES = [
    "Diablo II: Resurrected",
    "Diablo II Resurrected",
]


class WindowsPlatform(PlatformBase):
    """Windows platform implementation using win32gui."""

    def __init__(self, window_title: str | None = None):
        self._override_title = window_title

    def find_d2r_window(self) -> WindowInfo | None:
        try:
            import ctypes
            from ctypes import wintypes

            user32 = ctypes.windll.user32  # type: ignore[attr-defined]

            titles = [self._override_title] if self._override_title else D2R_WINDOW_TITLES

            # Callback to enumerate windows
            found: list[WindowInfo] = []

            @ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
            def enum_callback(hwnd, lparam):
                length = user32.GetWindowTextLengthW(hwnd)
                if length == 0:
                    return True
                buf = ctypes.create_unicode_buffer(length + 1)
                user32.GetWindowTextW(hwnd, buf, length + 1)
                title = buf.value

                for pattern in titles:
                    if pattern.lower() in title.lower():
                        rect = wintypes.RECT()
                        user32.GetWindowRect(hwnd, ctypes.byref(rect))
                        found.append(WindowInfo(
                            title=title,
                            x=rect.left,
                            y=rect.top,
                            width=rect.right - rect.left,
                            height=rect.bottom - rect.top,
                            handle=hwnd,
                        ))
                        return False  # Stop enumerating
                return True

            user32.EnumWindows(enum_callback, 0)
            return found[0] if found else None

        except Exception as e:
            logger.debug("Failed to find D2R window on Windows: %s", e)
            return None

    def get_config_dir(self) -> str:
        return str(Path.home() / "AppData" / "Roaming" / "d2eval")

    def get_data_dir(self) -> str:
        return str(Path.home() / "AppData" / "Roaming" / "d2eval")
