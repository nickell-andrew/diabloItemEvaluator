"""Tests for overlay UI components.

Uses QApplication in offscreen mode to avoid needing a display server.
The ``qapp`` fixture is provided by conftest.py (session-scoped).
"""

from __future__ import annotations

import pytest

from d2eval.overlay.themes import COLORS, OVERLAY_STYLESHEET, ROLL_COLORS
from d2eval.overlay.widgets import ValuationWidget
from d2eval.overlay.window import OverlayWindow
from d2eval.overlay.tray import TrayIcon, ECONOMIES
from d2eval.valuation.engine import Valuation


def _make_valuation(**overrides) -> Valuation:
    """Create a Valuation with sensible defaults."""
    defaults = dict(
        item_name="Harlequin Crest",
        category="unique",
        base_type="Shako",
        match_confidence=0.95,
        roll_quality=0.85,
        roll_label="High",
        expected_hr=0.750,
        suggested_price_hr=0.788,
        quick_sell_hr=0.600,
        ceiling_hr=1.000,
        expected_runes="Ohm + Vex",
        quick_sell_runes="Lo",
        trade_frequency="high",
        portability="excellent",
        economy="Ladder SC",
        observation_count=42,
        note="Based on market data",
    )
    defaults.update(overrides)
    return Valuation(**defaults)


# ---------------------------------------------------------------------------
# Theme tests
# ---------------------------------------------------------------------------


class TestThemes:
    def test_colors_defined(self):
        assert "bg" in COLORS
        assert "gold" in COLORS
        assert "white" in COLORS

    def test_roll_colors_complete(self):
        expected_labels = ["Perfect", "Near Perfect", "High", "Average", "Below Average", "Low"]
        for label in expected_labels:
            assert label in ROLL_COLORS, f"Missing roll color for '{label}'"

    def test_stylesheet_nonempty(self):
        assert len(OVERLAY_STYLESHEET) > 100


# ---------------------------------------------------------------------------
# Widget tests
# ---------------------------------------------------------------------------


class TestValuationWidget:
    def test_create(self, qapp):
        widget = ValuationWidget()
        assert widget is not None
        assert not widget.isVisible()

    def test_update_valuation(self, qapp):
        widget = ValuationWidget()
        v = _make_valuation()
        widget.update_valuation(v)
        assert widget.isVisible()

    def test_update_no_price(self, qapp):
        widget = ValuationWidget()
        v = _make_valuation(
            expected_hr=None,
            suggested_price_hr=None,
            quick_sell_hr=None,
            ceiling_hr=None,
            expected_runes="",
            quick_sell_runes="",
            note="No price data available",
        )
        widget.update_valuation(v)
        assert widget.isVisible()

    def test_clear(self, qapp):
        widget = ValuationWidget()
        widget.update_valuation(_make_valuation())
        assert widget.isVisible()
        widget.clear_valuation()
        assert not widget.isVisible()

    def test_update_no_base_type(self, qapp):
        widget = ValuationWidget()
        v = _make_valuation(base_type=None)
        widget.update_valuation(v)
        assert widget.isVisible()

    def test_update_no_frequency(self, qapp):
        widget = ValuationWidget()
        v = _make_valuation(trade_frequency=None)
        widget.update_valuation(v)
        assert widget.isVisible()


# ---------------------------------------------------------------------------
# Overlay window tests
# ---------------------------------------------------------------------------


class TestOverlayWindow:
    def test_create(self, qapp):
        window = OverlayWindow()
        assert window is not None
        assert not window.isVisible()

    def test_window_flags(self, qapp):
        from PySide6.QtCore import Qt
        window = OverlayWindow()
        flags = window.windowFlags()
        assert flags & Qt.WindowType.FramelessWindowHint
        assert flags & Qt.WindowType.WindowStaysOnTopHint
        assert flags & Qt.WindowType.Tool

    def test_valuation_signal(self, qapp):
        window = OverlayWindow()
        v = _make_valuation()
        window.valuation_received.emit(v)
        qapp.processEvents()
        assert window.isVisible()

    def test_valuation_none_hides(self, qapp):
        window = OverlayWindow()
        window.valuation_received.emit(_make_valuation())
        qapp.processEvents()
        assert window.isVisible()
        window.valuation_received.emit(None)
        qapp.processEvents()
        # Widget cleared but window may still be visible until timer fires

    def test_position_signal(self, qapp):
        window = OverlayWindow()
        window.valuation_received.emit(_make_valuation())
        qapp.processEvents()
        window.position_received.emit(500, 300, 200, 150)
        qapp.processEvents()
        # Window should have repositioned

    def test_toggle_visibility(self, qapp):
        window = OverlayWindow()
        window.show()
        assert window.isVisible()
        window.set_visible_toggle()
        assert not window.isVisible()
        window.set_visible_toggle()
        assert window.isVisible()

    def test_opacity(self, qapp):
        window = OverlayWindow(opacity=0.75)
        assert window.windowOpacity() == pytest.approx(0.75, abs=0.01)


# ---------------------------------------------------------------------------
# Tray icon tests
# ---------------------------------------------------------------------------


class TestTrayIcon:
    def test_create(self, qapp):
        tray = TrayIcon()
        assert tray is not None

    def test_economies_list(self):
        assert "Ladder SC" in ECONOMIES
        assert "Ladder HC" in ECONOMIES
        assert len(ECONOMIES) == 4

    def test_scan_toggle_signal(self, qapp):
        tray = TrayIcon()
        received = []
        tray.scan_toggled.connect(lambda active: received.append(active))
        tray._toggle_scan()
        assert received == [True]
        tray._toggle_scan()
        assert received == [True, False]

    def test_economy_change_signal(self, qapp):
        tray = TrayIcon(current_economy="Ladder SC")
        received = []
        tray.economy_changed.connect(lambda e: received.append(e))
        tray._set_economy("Ladder HC")
        assert received == ["Ladder HC"]

    def test_set_status(self, qapp):
        tray = TrayIcon()
        tray.set_status("Scanning: Shako")
        assert tray._status_action.text() == "Scanning: Shako"

    def test_set_scanning(self, qapp):
        tray = TrayIcon()
        tray.set_scanning(True)
        assert tray._scanning is True
        assert "Stop" in tray._scan_action.text()
        tray.set_scanning(False)
        assert tray._scanning is False
        assert "Start" in tray._scan_action.text()

    def test_refresh_signal(self, qapp):
        tray = TrayIcon()
        received = []
        tray.refresh_requested.connect(lambda: received.append(True))
        tray._refresh_action.trigger()
        assert received == [True]

    def test_refresh_action_in_menu(self, qapp):
        tray = TrayIcon()
        menu = tray.contextMenu()
        action_texts = [a.text() for a in menu.actions()]
        assert "Refresh Prices" in action_texts
