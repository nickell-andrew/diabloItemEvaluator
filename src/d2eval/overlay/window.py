"""Frameless translucent overlay window for displaying valuations."""

from __future__ import annotations

import logging
import sys

from PySide6.QtCore import QPoint, QTimer, Qt, Signal, Slot
from PySide6.QtGui import QScreen
from PySide6.QtWidgets import QApplication, QVBoxLayout, QWidget

from d2eval.overlay.themes import OVERLAY_STYLESHEET
from d2eval.overlay.widgets import ValuationWidget
from d2eval.valuation.engine import Valuation

logger = logging.getLogger(__name__)


class OverlayWindow(QWidget):
    """Frameless, translucent, always-on-top, click-through overlay.

    Displays item valuation data near the detected tooltip position.
    """

    # Signal to update valuation from non-GUI threads
    valuation_received = Signal(object)  # Valuation or None
    position_received = Signal(int, int, int, int)  # tooltip x, y, w, h

    def __init__(
        self,
        opacity: float = 0.9,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)

        self.setObjectName("overlay")
        self.setWindowTitle("d2eval")

        # Frameless, always on top, tool window (no taskbar entry)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowOpacity(opacity)

        # Enable click-through on supported platforms
        self._setup_click_through()

        self.setStyleSheet(OVERLAY_STYLESHEET)

        # Layout
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self._valuation_widget = ValuationWidget(self)
        layout.addWidget(self._valuation_widget)

        # Wire signals for thread-safe updates
        self.valuation_received.connect(self._on_valuation)
        self.position_received.connect(self._on_position)

        # Auto-hide timer: hide after N seconds of no updates
        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self._on_hide_timeout)
        self._hide_timeout_ms = 5000

        # Last known tooltip position
        self._tooltip_x = 0
        self._tooltip_y = 0
        self._tooltip_w = 0
        self._tooltip_h = 0

        self.setMinimumWidth(220)
        self.setMaximumWidth(350)
        self.hide()

    def _setup_click_through(self) -> None:
        """Make the overlay click-through on supported platforms."""
        if sys.platform == "win32":
            # Windows: set WS_EX_TRANSPARENT after window is shown
            # Deferred to showEvent
            pass
        else:
            # X11/Wayland: Qt supports input transparency via attribute
            self.setAttribute(
                Qt.WidgetAttribute.WA_TransparentForMouseEvents, True
            )

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if sys.platform == "win32":
            self._set_win32_click_through()

    def _set_win32_click_through(self) -> None:
        """Set WS_EX_TRANSPARENT on Windows for click-through."""
        try:
            import ctypes

            hwnd = int(self.winId())
            GWL_EXSTYLE = -20
            WS_EX_TRANSPARENT = 0x00000020
            WS_EX_LAYERED = 0x00080000
            user32 = ctypes.windll.user32  # type: ignore[attr-defined]
            style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            user32.SetWindowLongW(
                hwnd, GWL_EXSTYLE, style | WS_EX_TRANSPARENT | WS_EX_LAYERED
            )
        except Exception as e:
            logger.debug("Failed to set click-through on Windows: %s", e)

    @Slot(object)
    def _on_valuation(self, valuation: Valuation | None) -> None:
        """Handle new valuation data (thread-safe via signal)."""
        if valuation is None:
            self._valuation_widget.clear_valuation()
            self._hide_timer.start(self._hide_timeout_ms)
            return

        self._valuation_widget.update_valuation(valuation)
        self._reposition()
        self.show()
        self.raise_()
        self._hide_timer.start(self._hide_timeout_ms)

    @Slot(int, int, int, int)
    def _on_position(self, x: int, y: int, w: int, h: int) -> None:
        """Update the tooltip position for overlay placement."""
        self._tooltip_x = x
        self._tooltip_y = y
        self._tooltip_w = w
        self._tooltip_h = h
        if self.isVisible():
            self._reposition()

    def _reposition(self) -> None:
        """Position the overlay near the tooltip, avoiding screen edges."""
        screen = QApplication.primaryScreen()
        if not screen:
            return
        screen_geo = screen.availableGeometry()

        overlay_w = self.sizeHint().width()
        overlay_h = self.sizeHint().height()

        # Try placing to the right of the tooltip
        target_x = self._tooltip_x + self._tooltip_w + 10
        target_y = self._tooltip_y

        # If it goes off the right edge, place to the left
        if target_x + overlay_w > screen_geo.right():
            target_x = self._tooltip_x - overlay_w - 10

        # If it goes off the bottom, shift up
        if target_y + overlay_h > screen_geo.bottom():
            target_y = screen_geo.bottom() - overlay_h - 10

        # Clamp to screen
        target_x = max(screen_geo.left(), min(target_x, screen_geo.right() - overlay_w))
        target_y = max(screen_geo.top(), min(target_y, screen_geo.bottom() - overlay_h))

        self.move(QPoint(target_x, target_y))

    @Slot()
    def _on_hide_timeout(self) -> None:
        """Auto-hide when no updates for a while."""
        self.hide()

    def set_visible_toggle(self) -> None:
        """Toggle overlay visibility (for hotkey)."""
        if self.isVisible():
            self.hide()
        else:
            self.show()
            self.raise_()
