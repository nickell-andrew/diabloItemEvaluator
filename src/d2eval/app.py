"""Application orchestrator: threads, signals, lifecycle."""

from __future__ import annotations

import asyncio
import logging
import sys
import threading
from typing import Any

from PySide6.QtCore import QObject, Qt, QTimer, Signal, Slot
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QApplication

from d2eval.config import DATA_DIR, DB_PATH, AppConfig, load_config
from d2eval.logging_setup import setup_logging
from d2eval.db.connection import get_connection
from d2eval.overlay.settings_dialog import SettingsDialog
from d2eval.overlay.tray import TrayIcon
from d2eval.overlay.window import OverlayWindow
from d2eval.recognition.pipeline import PipelineResult, RecognitionPipeline
from d2eval.scraper.scheduler import ScraperScheduler
from d2eval.recognition.capture import ScreenCapture
from d2eval.recognition.detector import detect_tooltip
from d2eval.recognition.item_model import TooltipRegion
from d2eval.recognition.ocr_engine import OcrEngine
from d2eval.recognition.parser import parse_tooltip_text, stats_to_dict
from d2eval.recognition.preprocessor import detect_quality_from_color, preprocess_for_ocr
from d2eval.db.queries import get_economy_id, insert_scan_history
from d2eval.valuation.engine import Valuation, valuate_item

logger = logging.getLogger(__name__)


class CaptureWorker(QObject):
    """Runs the recognition pipeline in a background thread.

    Emits signals back to the Qt main thread when results are ready.
    """

    result_ready = Signal(object)    # PipelineResult or None
    status_changed = Signal(str)

    def __init__(self, config: AppConfig, window_title: str | None = None):
        super().__init__()
        self._config = config
        self._window_title = window_title
        self._running = False
        self._pipeline: RecognitionPipeline | None = None
        self._capture: ScreenCapture | None = None

    def start(self) -> None:
        """Start the capture loop in the current thread."""
        conn = get_connection(DB_PATH, init_schema=False)
        self._pipeline = RecognitionPipeline(
            conn=conn,
            economy=self._config.economy,
            ocr_lang=self._config.ocr.tesseract_lang,
            ocr_confidence_threshold=self._config.ocr.confidence_threshold,
            tessdata_dir=self._config.ocr.tessdata_dir,
        )
        self._capture = ScreenCapture(
            fps_idle=self._config.capture.fps_idle,
            fps_active=self._config.capture.fps_active,
            window_title=self._window_title,
        )
        self._running = True
        self.status_changed.emit("Scanning...")

        def frame_callback(frame):
            if not self._running:
                self._capture.stop()
                return
            result = self._pipeline.process_frame(frame)
            if result:
                self._capture.set_active(True)
                self.result_ready.emit(result)
            else:
                self._capture.set_active(False)

        try:
            self._capture.capture_loop(frame_callback)
        except Exception as e:
            logger.error("Capture loop error: %s", e)
        finally:
            self._running = False
            self.status_changed.emit("Idle")
            conn.close()

    def stop(self) -> None:
        """Signal the capture loop to stop."""
        self._running = False
        if self._capture:
            self._capture.stop()

    def set_economy(self, economy: str) -> None:
        """Update the economy used for valuation."""
        self._config.economy = economy
        if self._pipeline:
            self._pipeline.economy = economy


class D2EvalApp:
    """Main application orchestrator.

    Manages:
    - Qt event loop (main thread)
    - Overlay window (main thread)
    - System tray (main thread)
    - Capture + recognition thread (background)
    """

    def __init__(self, config: AppConfig | None = None, demo: bool = False):
        self._config = config or load_config()
        self._demo = demo
        self._demo_window_title = "d2eval Demo" if demo else None
        self._app: QApplication | None = None
        self._overlay: OverlayWindow | None = None
        self._tray: TrayIcon | None = None
        self._capture_worker: CaptureWorker | None = None
        self._capture_thread: threading.Thread | None = None
        self._hotkey_shortcut: QShortcut | None = None

    def run(self) -> int:
        """Launch the application. Returns exit code."""
        self._app = QApplication.instance() or QApplication(sys.argv)
        self._app.setQuitOnLastWindowClosed(False)

        # Setup logging with file rotation
        setup_logging(
            log_level=self._config.log_level,
            log_dir=DATA_DIR / "logs",
        )

        # Create overlay
        self._overlay = OverlayWindow(
            opacity=self._config.overlay.opacity,
        )

        # Create tray
        self._tray = TrayIcon(current_economy=self._config.economy)
        self._tray.scan_toggled.connect(self._on_scan_toggled)
        self._tray.economy_changed.connect(self._on_economy_changed)
        self._tray.refresh_requested.connect(self._on_refresh_requested)
        self._tray.settings_requested.connect(self._on_settings_requested)
        self._tray.history_requested.connect(self._on_history_requested)
        self._tray.quit_requested.connect(self._quit)
        self._tray.show()

        # Setup global hotkey for overlay toggle
        self._setup_hotkey()

        logger.info("d2eval started. Economy: %s", self._config.economy)

        # In demo mode, launch demo page and auto-start scanning
        if self._demo:
            self._launch_demo()

        return self._app.exec()

    def _launch_demo(self) -> None:
        """Open demo HTML page in the default browser and auto-start scanning."""
        import webbrowser
        from d2eval.config import BUNDLED_DATA_DIR

        demo_html = BUNDLED_DATA_DIR / "demo" / "demo.html"
        if demo_html.exists():
            webbrowser.open(demo_html.as_uri())
            logger.info("Opened demo page: %s", demo_html)
        else:
            logger.warning("Demo page not found: %s", demo_html)

        # Give the browser a moment to open, then start scanning
        QTimer.singleShot(2000, self._start_capture)

    def _setup_hotkey(self) -> None:
        """Bind the configured hotkey to toggle the overlay."""
        hotkey_str = self._config.overlay.hotkey
        if not hotkey_str:
            return

        key_seq = QKeySequence(hotkey_str)
        if key_seq.isEmpty():
            logger.warning("Invalid hotkey '%s', skipping", hotkey_str)
            return

        self._hotkey_shortcut = QShortcut(key_seq, self._overlay)
        self._hotkey_shortcut.setContext(Qt.ShortcutContext.ApplicationShortcut)
        self._hotkey_shortcut.activated.connect(self._overlay.set_visible_toggle)
        logger.info("Hotkey '%s' bound to overlay toggle", hotkey_str)

    @Slot()
    def _on_refresh_requested(self) -> None:
        """Trigger a price refresh in a background thread."""
        if self._tray:
            self._tray.set_status("Refreshing prices...")

        def _run_refresh():
            try:
                conn = get_connection(DB_PATH, init_schema=False)
                scheduler = ScraperScheduler(conn, self._config)
                asyncio.run(scheduler.initial_scrape())
                conn.close()
                logger.info("Price refresh completed")
            except Exception as e:
                logger.error("Price refresh failed: %s", e)

        thread = threading.Thread(
            target=_run_refresh,
            name="d2eval-refresh",
            daemon=True,
        )
        thread.start()

    @Slot()
    def _on_settings_requested(self) -> None:
        """Open the settings dialog."""
        dialog = SettingsDialog(self._config)
        dialog.settings_saved.connect(self._on_settings_saved)
        dialog.exec()

    @Slot(object)
    def _on_settings_saved(self, config: AppConfig) -> None:
        """Apply saved settings."""
        self._config = config

        # Live-update overlay opacity
        if self._overlay:
            self._overlay.setWindowOpacity(config.overlay.opacity)

        # Re-bind hotkey
        self._setup_hotkey()

        logger.info("Settings applied")

    @Slot()
    def _on_history_requested(self) -> None:
        """Open the scan history viewer."""
        from d2eval.overlay.history_dialog import HistoryDialog

        conn = get_connection(DB_PATH, init_schema=False)
        dialog = HistoryDialog(conn)
        dialog.exec()
        conn.close()

    @Slot(bool)
    def _on_scan_toggled(self, active: bool) -> None:
        """Start or stop the capture thread."""
        if active:
            self._start_capture()
        else:
            self._stop_capture()

    @Slot(str)
    def _on_economy_changed(self, economy: str) -> None:
        """Update economy across all components."""
        self._config.economy = economy
        if self._capture_worker:
            self._capture_worker.set_economy(economy)
        logger.info("Economy changed to: %s", economy)

    def _start_capture(self) -> None:
        """Start the background capture thread."""
        if self._capture_thread and self._capture_thread.is_alive():
            return

        self._capture_worker = CaptureWorker(self._config, window_title=self._demo_window_title)
        self._capture_worker.result_ready.connect(self._on_result)
        self._capture_worker.status_changed.connect(self._on_status)

        self._capture_thread = threading.Thread(
            target=self._capture_worker.start,
            name="d2eval-capture",
            daemon=True,
        )
        self._capture_thread.start()
        logger.info("Capture thread started")

    def _stop_capture(self) -> None:
        """Stop the background capture thread."""
        if self._capture_worker:
            self._capture_worker.stop()
            self._capture_worker = None

        if self._capture_thread:
            self._capture_thread.join(timeout=3.0)
            self._capture_thread = None

        if self._overlay:
            self._overlay.hide()

        logger.info("Capture thread stopped")

    @Slot(object)
    def _on_result(self, result: PipelineResult) -> None:
        """Handle a pipeline result from the capture thread."""
        if not self._overlay:
            return

        # Update tooltip position
        self._overlay.position_received.emit(
            result.tooltip.x,
            result.tooltip.y,
            result.tooltip.width,
            result.tooltip.height,
        )

        # Update valuation
        self._overlay.valuation_received.emit(result.valuation)

        # Update tray status
        if self._tray and result.valuation:
            self._tray.set_status(
                f"{result.valuation.item_name}: {result.valuation.expected_runes}"
            )

        # Record to scan history
        self._record_scan(result)

    def _record_scan(self, result: PipelineResult) -> None:
        """Save scan result to history database."""
        try:
            conn = get_connection(DB_PATH, init_schema=False)
            economy_id = get_economy_id(conn, self._config.economy)
            v = result.valuation
            insert_scan_history(
                conn,
                item_id=getattr(v, "item_id", None) if v else None,
                raw_ocr_text=result.ocr_text if hasattr(result, "ocr_text") else None,
                recognized_name=v.item_name if v else None,
                match_confidence=v.match_confidence if v else None,
                roll_quality=v.roll_quality if v else None,
                valuation_hr=v.expected_hr if v else None,
                economy_id=economy_id,
                screenshot_hash=result.screenshot_hash if hasattr(result, "screenshot_hash") else None,
            )
            conn.close()
        except Exception as e:
            logger.debug("Failed to record scan: %s", e)

    @Slot(str)
    def _on_status(self, status: str) -> None:
        if self._tray:
            self._tray.set_status(status)

    def _quit(self) -> None:
        """Shutdown the application."""
        self._stop_capture()
        if self._app:
            self._app.quit()
