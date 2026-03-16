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


def get_platform() -> PlatformBase:
    """Get the platform-specific implementation."""
    if sys.platform == "win32":
        from d2eval.platform.windows import WindowsPlatform
        return WindowsPlatform()
    else:
        from d2eval.platform.linux import LinuxPlatform
        return LinuxPlatform()
