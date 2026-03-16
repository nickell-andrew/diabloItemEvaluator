"""Settings dialog for configuring d2eval."""

from __future__ import annotations

import logging
from dataclasses import asdict
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSlider,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from d2eval.config import CONFIG_DIR, AppConfig
from d2eval.overlay.tray import ECONOMIES

logger = logging.getLogger(__name__)


def _write_config_toml(path: Path, config: AppConfig) -> None:
    """Write config to TOML file (simple serializer for flat sections)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    lines: list[str] = []

    lines.append("[general]")
    lines.append(f'economy = "{config.economy}"')
    lines.append(f'log_level = "{config.log_level}"')
    lines.append("")

    lines.append("[capture]")
    lines.append(f"fps_idle = {config.capture.fps_idle}")
    lines.append(f"fps_active = {config.capture.fps_active}")
    lines.append(f"monitor = {config.capture.monitor}")
    lines.append("")

    lines.append("[ocr]")
    lines.append(f'engine = "{config.ocr.engine}"')
    lines.append(f"confidence_threshold = {config.ocr.confidence_threshold}")
    lines.append(f'tesseract_lang = "{config.ocr.tesseract_lang}"')
    lines.append("")

    lines.append("[scraper]")
    lines.append(f"refresh_threshold_hours = {config.scraper.refresh_threshold_hours}")
    lines.append(f"periodic_refresh_hours = {config.scraper.periodic_refresh_hours}")
    lines.append(f"traderie_rps = {config.scraper.traderie_rps}")
    lines.append(f"d2trader_rps = {config.scraper.d2trader_rps}")
    lines.append(f"diablo2io_rps = {config.scraper.diablo2io_rps}")
    lines.append("")

    lines.append("[overlay]")
    lines.append(f"enabled = {'true' if config.overlay.enabled else 'false'}")
    lines.append(f'hotkey = "{config.overlay.hotkey}"')
    lines.append(f"opacity = {config.overlay.opacity}")
    lines.append(f'position = "{config.overlay.position}"')
    lines.append("")

    lines.append("[d2jsp]")
    lines.append(f"fg_per_ber = {config.d2jsp.fg_per_ber}")
    lines.append("")

    path.write_text("\n".join(lines), encoding="utf-8")


class SettingsDialog(QDialog):
    """Tabbed settings dialog for all d2eval configuration."""

    settings_saved = Signal(object)  # AppConfig

    def __init__(self, config: AppConfig, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle("d2eval Settings")
        self.setMinimumWidth(420)
        self._config = config

        layout = QVBoxLayout(self)

        # Tabs
        self._tabs = QTabWidget()
        layout.addWidget(self._tabs)

        self._build_general_tab()
        self._build_capture_tab()
        self._build_ocr_tab()
        self._build_overlay_tab()
        self._build_scraper_tab()
        self._build_d2jsp_tab()

        # Buttons
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()
        save_btn = QPushButton("Save")
        save_btn.clicked.connect(self._save)
        cancel_btn = QPushButton("Cancel")
        cancel_btn.clicked.connect(self.reject)
        btn_layout.addWidget(save_btn)
        btn_layout.addWidget(cancel_btn)
        layout.addLayout(btn_layout)

    def _build_general_tab(self) -> None:
        tab = QWidget()
        form = QFormLayout(tab)

        self._economy_combo = QComboBox()
        self._economy_combo.addItems(ECONOMIES)
        self._economy_combo.setCurrentText(self._config.economy)
        form.addRow("Economy:", self._economy_combo)

        self._log_level_combo = QComboBox()
        self._log_level_combo.addItems(["DEBUG", "INFO", "WARNING", "ERROR"])
        self._log_level_combo.setCurrentText(self._config.log_level)
        form.addRow("Log Level:", self._log_level_combo)

        self._tabs.addTab(tab, "General")

    def _build_capture_tab(self) -> None:
        tab = QWidget()
        form = QFormLayout(tab)

        self._fps_idle_spin = QDoubleSpinBox()
        self._fps_idle_spin.setRange(1.0, 30.0)
        self._fps_idle_spin.setSingleStep(1.0)
        self._fps_idle_spin.setValue(self._config.capture.fps_idle)
        self._fps_idle_spin.setSuffix(" FPS")
        form.addRow("Idle FPS:", self._fps_idle_spin)

        self._fps_active_spin = QDoubleSpinBox()
        self._fps_active_spin.setRange(1.0, 60.0)
        self._fps_active_spin.setSingleStep(1.0)
        self._fps_active_spin.setValue(self._config.capture.fps_active)
        self._fps_active_spin.setSuffix(" FPS")
        form.addRow("Active FPS:", self._fps_active_spin)

        self._monitor_spin = QSpinBox()
        self._monitor_spin.setRange(0, 9)
        self._monitor_spin.setValue(self._config.capture.monitor)
        form.addRow("Monitor:", self._monitor_spin)

        self._tabs.addTab(tab, "Capture")

    def _build_ocr_tab(self) -> None:
        tab = QWidget()
        form = QFormLayout(tab)

        self._ocr_engine_combo = QComboBox()
        self._ocr_engine_combo.addItems(["tesseract", "paddleocr"])
        self._ocr_engine_combo.setCurrentText(self._config.ocr.engine)
        form.addRow("OCR Engine:", self._ocr_engine_combo)

        self._confidence_spin = QDoubleSpinBox()
        self._confidence_spin.setRange(0.0, 100.0)
        self._confidence_spin.setSingleStep(5.0)
        self._confidence_spin.setValue(self._config.ocr.confidence_threshold)
        self._confidence_spin.setSuffix("%")
        form.addRow("Confidence Threshold:", self._confidence_spin)

        self._tesseract_lang_edit = QLineEdit(self._config.ocr.tesseract_lang)
        form.addRow("Tesseract Language:", self._tesseract_lang_edit)

        self._tabs.addTab(tab, "OCR")

    def _build_overlay_tab(self) -> None:
        tab = QWidget()
        form = QFormLayout(tab)

        self._overlay_enabled_check = QCheckBox()
        self._overlay_enabled_check.setChecked(self._config.overlay.enabled)
        form.addRow("Enabled:", self._overlay_enabled_check)

        self._hotkey_edit = QLineEdit(self._config.overlay.hotkey)
        self._hotkey_edit.setPlaceholderText("e.g. alt+v")
        form.addRow("Toggle Hotkey:", self._hotkey_edit)

        self._opacity_slider = QSlider(Qt.Orientation.Horizontal)
        self._opacity_slider.setRange(10, 100)
        self._opacity_slider.setValue(int(self._config.overlay.opacity * 100))
        self._opacity_label = QLabel(f"{self._config.overlay.opacity:.0%}")
        self._opacity_slider.valueChanged.connect(
            lambda v: self._opacity_label.setText(f"{v}%")
        )
        opacity_layout = QHBoxLayout()
        opacity_layout.addWidget(self._opacity_slider)
        opacity_layout.addWidget(self._opacity_label)
        opacity_widget = QWidget()
        opacity_widget.setLayout(opacity_layout)
        form.addRow("Opacity:", opacity_widget)

        self._position_combo = QComboBox()
        self._position_combo.addItems(["near_tooltip", "corner"])
        self._position_combo.setCurrentText(self._config.overlay.position)
        form.addRow("Position:", self._position_combo)

        self._tabs.addTab(tab, "Overlay")

    def _build_scraper_tab(self) -> None:
        tab = QWidget()
        form = QFormLayout(tab)

        self._refresh_threshold_spin = QSpinBox()
        self._refresh_threshold_spin.setRange(1, 168)
        self._refresh_threshold_spin.setValue(self._config.scraper.refresh_threshold_hours)
        self._refresh_threshold_spin.setSuffix(" hours")
        form.addRow("Refresh Threshold:", self._refresh_threshold_spin)

        self._periodic_refresh_spin = QSpinBox()
        self._periodic_refresh_spin.setRange(1, 48)
        self._periodic_refresh_spin.setValue(self._config.scraper.periodic_refresh_hours)
        self._periodic_refresh_spin.setSuffix(" hours")
        form.addRow("Periodic Refresh:", self._periodic_refresh_spin)

        self._tabs.addTab(tab, "Scraper")

    def _build_d2jsp_tab(self) -> None:
        tab = QWidget()
        form = QFormLayout(tab)

        self._fg_per_ber_spin = QDoubleSpinBox()
        self._fg_per_ber_spin.setRange(1.0, 10000.0)
        self._fg_per_ber_spin.setSingleStep(10.0)
        self._fg_per_ber_spin.setValue(self._config.d2jsp.fg_per_ber)
        self._fg_per_ber_spin.setSuffix(" fg")
        form.addRow("FG per Ber:", self._fg_per_ber_spin)

        self._tabs.addTab(tab, "d2jsp")

    def _save(self) -> None:
        """Apply widget values to config and write to disk."""
        # General
        self._config.economy = self._economy_combo.currentText()
        self._config.log_level = self._log_level_combo.currentText()

        # Capture
        self._config.capture.fps_idle = self._fps_idle_spin.value()
        self._config.capture.fps_active = self._fps_active_spin.value()
        self._config.capture.monitor = self._monitor_spin.value()

        # OCR
        self._config.ocr.engine = self._ocr_engine_combo.currentText()
        self._config.ocr.confidence_threshold = self._confidence_spin.value()
        self._config.ocr.tesseract_lang = self._tesseract_lang_edit.text()

        # Overlay
        self._config.overlay.enabled = self._overlay_enabled_check.isChecked()
        self._config.overlay.hotkey = self._hotkey_edit.text()
        self._config.overlay.opacity = self._opacity_slider.value() / 100.0
        self._config.overlay.position = self._position_combo.currentText()

        # Scraper
        self._config.scraper.refresh_threshold_hours = self._refresh_threshold_spin.value()
        self._config.scraper.periodic_refresh_hours = self._periodic_refresh_spin.value()

        # d2jsp
        self._config.d2jsp.fg_per_ber = self._fg_per_ber_spin.value()

        # Write to user config
        config_path = CONFIG_DIR / "config.toml"
        _write_config_toml(config_path, self._config)
        logger.info("Settings saved to %s", config_path)

        self.settings_saved.emit(self._config)
        self.accept()
