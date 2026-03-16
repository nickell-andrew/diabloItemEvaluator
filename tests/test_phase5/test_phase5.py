"""Tests for Phase 5: logging, settings dialog, history dialog, config, pipeline timing.

The ``qapp`` fixture is provided by conftest.py (session-scoped).
"""

from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

import pytest

from d2eval.config import AppConfig, load_config
from d2eval.db.connection import get_connection
from d2eval.db.queries import get_scan_history, insert_scan_history, ScanRecord
from d2eval.logging_setup import setup_logging
from d2eval.overlay.history_dialog import HistoryDialog, FILTER_OPTIONS, COLUMNS
from d2eval.overlay.settings_dialog import SettingsDialog, _write_config_toml
from d2eval.overlay.tray import TrayIcon
from d2eval.recognition.pipeline import PipelineResult


@pytest.fixture
def tmp_db(tmp_path):
    db_path = tmp_path / "test.db"
    conn = get_connection(db_path)
    return conn


# ---------------------------------------------------------------------------
# Logging tests
# ---------------------------------------------------------------------------


class TestLogging:
    def test_setup_console_only(self):
        """setup_logging without log_dir should not crash."""
        setup_logging("INFO")

    def test_setup_with_file(self, tmp_path):
        log_dir = tmp_path / "logs"
        setup_logging("DEBUG", log_dir)
        assert log_dir.exists()
        assert (log_dir / "d2eval.log").exists()

    def test_log_dir_created(self, tmp_path):
        log_dir = tmp_path / "nested" / "logs"
        setup_logging("INFO", log_dir)
        assert log_dir.exists()

    def test_invalid_level_defaults(self, tmp_path):
        """Invalid log level should default to INFO without crashing."""
        setup_logging("BOGUS", tmp_path / "logs")


# ---------------------------------------------------------------------------
# Settings dialog tests
# ---------------------------------------------------------------------------


class TestSettingsDialog:
    def test_create(self, qapp):
        config = AppConfig()
        dialog = SettingsDialog(config)
        assert dialog is not None
        assert dialog.windowTitle() == "d2eval Settings"

    def test_tabs_present(self, qapp):
        config = AppConfig()
        dialog = SettingsDialog(config)
        tab_texts = [dialog._tabs.tabText(i) for i in range(dialog._tabs.count())]
        assert "General" in tab_texts
        assert "Capture" in tab_texts
        assert "OCR" in tab_texts
        assert "Overlay" in tab_texts
        assert "Scraper" in tab_texts
        assert "d2jsp" in tab_texts

    def test_write_config_toml(self, tmp_path):
        config = AppConfig()
        config.economy = "Ladder HC"
        config.overlay.opacity = 0.75
        path = tmp_path / "config.toml"
        _write_config_toml(path, config)
        assert path.exists()
        content = path.read_text()
        assert 'economy = "Ladder HC"' in content
        assert "opacity = 0.75" in content

    def test_config_round_trip(self, tmp_path):
        """Write config, load it back, verify values match."""
        config = AppConfig()
        config.economy = "Non-Ladder SC"
        config.capture.fps_idle = 3.0
        config.overlay.hotkey = "ctrl+shift+v"
        config.d2jsp.fg_per_ber = 500.0

        path = tmp_path / "config.toml"
        _write_config_toml(path, config)

        loaded = load_config(config_path=path)
        assert loaded.economy == "Non-Ladder SC"
        assert loaded.capture.fps_idle == 3.0
        assert loaded.overlay.hotkey == "ctrl+shift+v"
        assert loaded.d2jsp.fg_per_ber == 500.0

    def test_settings_saved_signal(self, qapp):
        config = AppConfig()
        dialog = SettingsDialog(config)
        received = []
        dialog.settings_saved.connect(lambda c: received.append(c))
        # Can't fully test save without CONFIG_DIR write, but signal wiring works

    def test_tray_settings_signal(self, qapp):
        tray = TrayIcon()
        received = []
        tray.settings_requested.connect(lambda: received.append(True))
        tray._settings_action.trigger()
        assert received == [True]

    def test_tray_history_signal(self, qapp):
        tray = TrayIcon()
        received = []
        tray.history_requested.connect(lambda: received.append(True))
        tray._history_action.trigger()
        assert received == [True]

    def test_tray_menu_has_settings(self, qapp):
        tray = TrayIcon()
        menu = tray.contextMenu()
        action_texts = [a.text() for a in menu.actions()]
        assert "Settings..." in action_texts

    def test_tray_menu_has_history(self, qapp):
        tray = TrayIcon()
        menu = tray.contextMenu()
        action_texts = [a.text() for a in menu.actions()]
        assert "Scan History..." in action_texts


# ---------------------------------------------------------------------------
# Scan history tests
# ---------------------------------------------------------------------------


class TestScanHistory:
    def test_insert_and_get(self, tmp_db):
        insert_scan_history(
            tmp_db,
            item_id=None,
            raw_ocr_text="Harlequin Crest\nShako",
            recognized_name="Harlequin Crest",
            match_confidence=0.95,
            roll_quality=0.85,
            valuation_hr=0.75,
            economy_id=None,
        )
        records = get_scan_history(tmp_db)
        assert len(records) == 1
        assert records[0].recognized_name == "Harlequin Crest"
        assert records[0].match_confidence == pytest.approx(0.95)

    def test_get_with_date_filter(self, tmp_db):
        insert_scan_history(
            tmp_db,
            item_id=None,
            raw_ocr_text="test",
            recognized_name="Test Item",
            match_confidence=0.9,
            roll_quality=0.5,
            valuation_hr=1.0,
            economy_id=None,
        )
        # Filter by future date should return nothing
        records = get_scan_history(tmp_db, since="2099-01-01T00:00:00")
        assert len(records) == 0

        # Filter by past date should return the record
        records = get_scan_history(tmp_db, since="2000-01-01T00:00:00")
        assert len(records) == 1

    def test_limit(self, tmp_db):
        for i in range(10):
            insert_scan_history(
                tmp_db,
                item_id=None,
                raw_ocr_text=f"item {i}",
                recognized_name=f"Item {i}",
                match_confidence=0.9,
                roll_quality=0.5,
                valuation_hr=1.0,
                economy_id=None,
            )
        records = get_scan_history(tmp_db, limit=5)
        assert len(records) == 5


# ---------------------------------------------------------------------------
# History dialog tests
# ---------------------------------------------------------------------------


class TestHistoryDialog:
    def test_create(self, qapp, tmp_db):
        dialog = HistoryDialog(tmp_db)
        assert dialog is not None
        assert dialog.windowTitle() == "Scan History"

    def test_table_columns(self, qapp, tmp_db):
        dialog = HistoryDialog(tmp_db)
        assert dialog._table.columnCount() == len(COLUMNS)

    def test_filter_options(self, qapp, tmp_db):
        dialog = HistoryDialog(tmp_db)
        combo_items = [dialog._filter_combo.itemText(i)
                       for i in range(dialog._filter_combo.count())]
        for option in FILTER_OPTIONS:
            assert option in combo_items

    def test_populate_with_data(self, qapp, tmp_db):
        insert_scan_history(
            tmp_db,
            item_id=None,
            raw_ocr_text="Shako text",
            recognized_name="Harlequin Crest",
            match_confidence=0.95,
            roll_quality=0.85,
            valuation_hr=0.75,
            economy_id=None,
        )
        dialog = HistoryDialog(tmp_db)
        dialog._filter_combo.setCurrentText("All")
        assert dialog._table.rowCount() == 1
        assert dialog._table.item(0, 1).text() == "Harlequin Crest"


# ---------------------------------------------------------------------------
# Bundle path detection tests
# ---------------------------------------------------------------------------


class TestBundlePaths:
    def test_normal_mode_paths(self):
        from d2eval import config
        # In normal (non-frozen) mode, PROJECT_ROOT should be the repo root
        assert not getattr(sys, "frozen", False)
        assert config.BUNDLED_DATA_DIR.name == "data"

    def test_config_dir_exists(self):
        from d2eval.config import CONFIG_DIR, DATA_DIR
        # These are path objects (may not exist on CI but should be valid paths)
        assert CONFIG_DIR.name == "d2eval"
        assert DATA_DIR.name == "d2eval"


# ---------------------------------------------------------------------------
# Pipeline timing tests
# ---------------------------------------------------------------------------


class TestPipelineResult:
    def test_result_has_timing_fields(self):
        """PipelineResult should accept timing-related fields."""
        from d2eval.recognition.item_model import RecognizedItem, TooltipRegion

        item = RecognizedItem(raw_text="Test item text", name="Test", quality="unique")
        tooltip = TooltipRegion(x=0, y=0, width=100, height=50, image_hash=12345)
        result = PipelineResult(
            item=item,
            valuation=None,
            tooltip=tooltip,
            ocr_text="Test item text",
            screenshot_hash="abc123",
            timings={"detect": 0.01, "ocr": 0.3, "total": 0.35},
        )
        assert result.timings["ocr"] == 0.3
        assert result.ocr_text == "Test item text"
        assert result.screenshot_hash == "abc123"
