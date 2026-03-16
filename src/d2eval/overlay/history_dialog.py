"""Scan history viewer dialog."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from d2eval.db.queries import get_scan_history, ScanRecord


FILTER_OPTIONS = {
    "Last 24 hours": 1,
    "Last 7 days": 7,
    "Last 30 days": 30,
    "All": 0,
}

COLUMNS = ["Time", "Item", "Confidence", "Roll Quality", "Value (HR)"]


class HistoryDialog(QDialog):
    """Dialog showing scan history from the database."""

    def __init__(self, conn: sqlite3.Connection, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle("Scan History")
        self.setMinimumSize(650, 400)
        self._conn = conn

        layout = QVBoxLayout(self)

        # Filter bar
        filter_layout = QHBoxLayout()
        filter_layout.addWidget(QLabel("Show:"))
        self._filter_combo = QComboBox()
        self._filter_combo.addItems(FILTER_OPTIONS.keys())
        self._filter_combo.setCurrentText("Last 7 days")
        self._filter_combo.currentTextChanged.connect(self._refresh)
        filter_layout.addWidget(self._filter_combo)
        filter_layout.addStretch()
        layout.addLayout(filter_layout)

        # Splitter: table on top, detail pane below
        splitter = QSplitter(Qt.Orientation.Vertical)

        # Table
        self._table = QTableWidget()
        self._table.setColumnCount(len(COLUMNS))
        self._table.setHorizontalHeaderLabels(COLUMNS)
        self._table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self._table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._table.horizontalHeader().setStretchLastSection(True)
        self._table.currentCellChanged.connect(self._on_row_selected)
        splitter.addWidget(self._table)

        # Detail pane
        self._detail = QTextEdit()
        self._detail.setReadOnly(True)
        self._detail.setPlaceholderText("Select a scan to view OCR text")
        splitter.addWidget(self._detail)

        splitter.setSizes([280, 120])
        layout.addWidget(splitter)

        self._records: list[ScanRecord] = []
        self._refresh()

    def _refresh(self) -> None:
        """Reload data from the database with current filter."""
        days = FILTER_OPTIONS.get(self._filter_combo.currentText(), 0)
        since = None
        if days > 0:
            since = (datetime.utcnow() - timedelta(days=days)).isoformat()

        self._records = get_scan_history(self._conn, limit=500, since=since)
        self._populate_table()

    def _populate_table(self) -> None:
        self._table.setRowCount(len(self._records))
        for row_idx, record in enumerate(self._records):
            self._table.setItem(row_idx, 0, QTableWidgetItem(record.scanned_at or ""))
            self._table.setItem(row_idx, 1, QTableWidgetItem(record.recognized_name or ""))
            self._table.setItem(
                row_idx, 2,
                QTableWidgetItem(f"{record.match_confidence:.0%}" if record.match_confidence else ""),
            )
            self._table.setItem(
                row_idx, 3,
                QTableWidgetItem(f"{record.roll_quality:.0%}" if record.roll_quality else ""),
            )
            self._table.setItem(
                row_idx, 4,
                QTableWidgetItem(f"{record.valuation_hr:.3f}" if record.valuation_hr else ""),
            )
        self._table.resizeColumnsToContents()

    def _on_row_selected(self, row: int, _col: int, _prev_row: int, _prev_col: int) -> None:
        if 0 <= row < len(self._records):
            record = self._records[row]
            self._detail.setPlainText(record.raw_ocr_text or "(no OCR text)")
