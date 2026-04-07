"""Screen capture using mss with platform-specific window detection."""

from __future__ import annotations

import logging
import time
from threading import Event
from typing import Callable

import mss
import numpy as np

from d2eval.platform.common import get_platform, WindowInfo

logger = logging.getLogger(__name__)


class ScreenCapture:
    """Captures screen frames using mss, optionally targeting the D2R window."""

    def __init__(
        self,
        fps_idle: float = 5.0,
        fps_active: float = 15.0,
        monitor: int = 0,
        window_title: str | None = None,
    ):
        self.fps_idle = fps_idle
        self.fps_active = fps_active
        self.monitor = monitor
        self.stop_event = Event()
        self._platform = get_platform(window_title=window_title)
        self._sct: mss.mss | None = None
        self._active = False  # Whether a tooltip was recently detected

    @property
    def current_fps(self) -> float:
        return self.fps_active if self._active else self.fps_idle

    def set_active(self, active: bool) -> None:
        """Toggle between idle and active capture rate."""
        self._active = active

    def capture_frame(self) -> np.ndarray | None:
        """Capture a single frame. Returns BGR numpy array or None on failure."""
        if self._sct is None:
            self._sct = mss.mss()

        try:
            # Try to find D2R window for targeted capture
            window = self._platform.find_d2r_window()
            if window:
                region = {
                    "left": window.x,
                    "top": window.y,
                    "width": window.width,
                    "height": window.height,
                }
            else:
                # Fall back to full monitor capture
                monitors = self._sct.monitors
                if self.monitor < len(monitors):
                    region = monitors[self.monitor]
                else:
                    region = monitors[0]

            screenshot = self._sct.grab(region)
            # Convert BGRA to BGR numpy array
            frame = np.array(screenshot)[:, :, :3]  # Drop alpha channel
            return frame

        except Exception as e:
            logger.debug("Screen capture failed: %s", e)
            return None

    def capture_loop(
        self,
        callback: Callable[[np.ndarray], None],
    ) -> None:
        """Main capture loop. Calls callback(frame) for each captured frame.

        Runs until stop_event is set.
        """
        logger.info("Starting capture loop (idle=%.1f FPS, active=%.1f FPS)",
                     self.fps_idle, self.fps_active)

        while not self.stop_event.is_set():
            start = time.monotonic()

            frame = self.capture_frame()
            if frame is not None:
                try:
                    callback(frame)
                except Exception as e:
                    logger.error("Capture callback error: %s", e)

            # Sleep for the remainder of the frame interval
            elapsed = time.monotonic() - start
            interval = 1.0 / self.current_fps
            sleep_time = max(0, interval - elapsed)
            if sleep_time > 0:
                self.stop_event.wait(timeout=sleep_time)

        logger.info("Capture loop stopped")

    def stop(self) -> None:
        """Signal the capture loop to stop."""
        self.stop_event.set()

    def close(self) -> None:
        """Release mss resources."""
        self.stop()
        if self._sct:
            self._sct.close()
            self._sct = None
