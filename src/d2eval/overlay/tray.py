"""System tray icon and menu."""

from __future__ import annotations

import logging
from typing import Callable

from PySide6.QtCore import Signal
from PySide6.QtGui import QAction, QIcon, QPixmap, QPainter, QColor, QFont
from PySide6.QtWidgets import QMenu, QSystemTrayIcon, QWidget

logger = logging.getLogger(__name__)

# Available economies
ECONOMIES = [
    "Ladder SC",
    "Ladder HC",
    "Non-Ladder SC",
    "Non-Ladder HC",
]


def _create_tray_icon() -> QIcon:
    """Create a simple 'd2' icon for the system tray."""
    size = 64
    pixmap = QPixmap(size, size)
    pixmap.fill(QColor(0, 0, 0, 0))  # Transparent

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)

    # Dark circle background
    painter.setBrush(QColor("#1a1a2e"))
    painter.setPen(QColor("#d4af37"))
    painter.drawEllipse(2, 2, size - 4, size - 4)

    # "d2" text
    font = QFont("Arial", 24, QFont.Weight.Bold)
    painter.setFont(font)
    painter.setPen(QColor("#d4af37"))
    painter.drawText(pixmap.rect(), 0x0084, "d2")  # AlignCenter

    painter.end()
    return QIcon(pixmap)


class TrayIcon(QSystemTrayIcon):
    """System tray icon with controls for the recognition pipeline."""

    economy_changed = Signal(str)
    scan_toggled = Signal(bool)
    refresh_requested = Signal()
    settings_requested = Signal()
    history_requested = Signal()
    quit_requested = Signal()

    def __init__(
        self,
        current_economy: str = "Ladder SC",
        parent: QWidget | None = None,
    ):
        super().__init__(parent)

        self.setIcon(_create_tray_icon())
        self.setToolTip("d2eval - D2R Item Evaluator")

        self._scanning = False
        self._current_economy = current_economy

        self._build_menu()
        self.activated.connect(self._on_activated)

    def _build_menu(self) -> None:
        menu = QMenu()

        # Status header
        self._status_action = QAction("Idle", menu)
        self._status_action.setEnabled(False)
        menu.addAction(self._status_action)

        menu.addSeparator()

        # Start/Stop scanning
        self._scan_action = QAction("Start Scanning", menu)
        self._scan_action.triggered.connect(self._toggle_scan)
        menu.addAction(self._scan_action)

        menu.addSeparator()

        # Economy selector submenu
        economy_menu = QMenu("Economy", menu)
        self._economy_actions: list[QAction] = []
        for econ in ECONOMIES:
            action = QAction(econ, economy_menu)
            action.setCheckable(True)
            action.setChecked(econ == self._current_economy)
            action.triggered.connect(lambda checked, e=econ: self._set_economy(e))
            economy_menu.addAction(action)
            self._economy_actions.append(action)
        menu.addMenu(economy_menu)

        # Refresh prices
        self._refresh_action = QAction("Refresh Prices", menu)
        self._refresh_action.triggered.connect(self.refresh_requested.emit)
        menu.addAction(self._refresh_action)

        # Scan history
        self._history_action = QAction("Scan History...", menu)
        self._history_action.triggered.connect(self.history_requested.emit)
        menu.addAction(self._history_action)

        menu.addSeparator()

        # Settings
        self._settings_action = QAction("Settings...", menu)
        self._settings_action.triggered.connect(self.settings_requested.emit)
        menu.addAction(self._settings_action)

        menu.addSeparator()

        # Quit
        quit_action = QAction("Quit", menu)
        quit_action.triggered.connect(self.quit_requested.emit)
        menu.addAction(quit_action)

        self.setContextMenu(menu)

    def _toggle_scan(self) -> None:
        self._scanning = not self._scanning
        if self._scanning:
            self._scan_action.setText("Stop Scanning")
            self._status_action.setText("Scanning...")
        else:
            self._scan_action.setText("Start Scanning")
            self._status_action.setText("Idle")
        self.scan_toggled.emit(self._scanning)

    def _set_economy(self, economy: str) -> None:
        self._current_economy = economy
        for action in self._economy_actions:
            action.setChecked(action.text() == economy)
        self.economy_changed.emit(economy)

    def _on_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            self._toggle_scan()

    def set_status(self, text: str) -> None:
        """Update the status display in the tray menu."""
        self._status_action.setText(text)

    def set_scanning(self, active: bool) -> None:
        """Update scan state from external control."""
        self._scanning = active
        if active:
            self._scan_action.setText("Stop Scanning")
            self._status_action.setText("Scanning...")
        else:
            self._scan_action.setText("Start Scanning")
            self._status_action.setText("Idle")
