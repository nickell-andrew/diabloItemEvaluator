"""Platform detection and shared abstractions."""

from __future__ import annotations

import sys
from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass
class WindowInfo:
    """Information about the D2R game window."""
    title: str
    x: int
    y: int
    width: int
    height: int
    handle: int | None = None  # HWND on Windows, XID on Linux


class PlatformBase(ABC):
    """Abstract platform interface."""

    @abstractmethod
    def find_d2r_window(self) -> WindowInfo | None:
        """Find the D2R game window. Returns None if not found."""
        ...

    @abstractmethod
    def get_config_dir(self) -> str:
        ...

    @abstractmethod
    def get_data_dir(self) -> str:
        ...


def get_platform(window_title: str | None = None) -> PlatformBase:
    """Get the platform-specific implementation.

    Args:
        window_title: Optional override to target a specific window by title.
                      Used in demo mode to target a browser window instead of D2R.
    """
    if sys.platform == "win32":
        from d2eval.platform.windows import WindowsPlatform
        return WindowsPlatform(window_title=window_title)
    elif sys.platform == "darwin":
        from d2eval.platform.macos import MacOSPlatform
        return MacOSPlatform(window_title=window_title)
    else:
        from d2eval.platform.linux import LinuxPlatform
        return LinuxPlatform(window_title=window_title)
