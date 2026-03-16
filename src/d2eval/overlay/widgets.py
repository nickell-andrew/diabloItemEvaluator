"""Valuation display widget for the overlay."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QVBoxLayout,
    QWidget,
)

from d2eval.overlay.themes import COLORS, FREQUENCY_COLORS, ROLL_COLORS
from d2eval.valuation.engine import Valuation


class ValuationWidget(QWidget):
    """Widget that displays item valuation info in the overlay."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._build_ui()
        self.hide()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(4)

        # Item name
        self._name_label = QLabel()
        self._name_label.setObjectName("item_name")
        self._name_label.setWordWrap(True)
        layout.addWidget(self._name_label)

        # Base type
        self._base_label = QLabel()
        self._base_label.setObjectName("base_type")
        layout.addWidget(self._base_label)

        # Separator
        sep = QWidget()
        sep.setFixedHeight(1)
        sep.setStyleSheet(f"background-color: {COLORS['border']};")
        layout.addWidget(sep)

        # HR value row
        hr_row = QHBoxLayout()
        hr_row.setSpacing(8)

        self._hr_label = QLabel()
        self._hr_label.setObjectName("hr_value")
        hr_row.addWidget(self._hr_label)

        self._rune_label = QLabel()
        self._rune_label.setObjectName("rune_value")
        self._rune_label.setAlignment(Qt.AlignmentFlag.AlignBottom)
        hr_row.addWidget(self._rune_label)

        hr_row.addStretch()
        layout.addLayout(hr_row)

        # Price details row
        price_row = QHBoxLayout()
        price_row.setSpacing(16)

        self._suggested_label = QLabel()
        price_row.addWidget(self._suggested_label)

        self._quick_sell_label = QLabel()
        price_row.addWidget(self._quick_sell_label)

        price_row.addStretch()
        layout.addLayout(price_row)

        # Roll quality bar
        roll_row = QHBoxLayout()
        roll_row.setSpacing(6)

        roll_label = QLabel("Roll")
        roll_label.setObjectName("section_label")
        roll_label.setFixedWidth(28)
        roll_row.addWidget(roll_label)

        self._roll_bar = QProgressBar()
        self._roll_bar.setRange(0, 100)
        self._roll_bar.setTextVisible(True)
        roll_row.addWidget(self._roll_bar)

        layout.addLayout(roll_row)

        # Bottom row: trade frequency, portability, match confidence
        bottom_row = QHBoxLayout()
        bottom_row.setSpacing(12)

        self._frequency_label = QLabel()
        bottom_row.addWidget(self._frequency_label)

        self._portability_label = QLabel()
        bottom_row.addWidget(self._portability_label)

        self._confidence_label = QLabel()
        bottom_row.addWidget(self._confidence_label)

        bottom_row.addStretch()
        layout.addLayout(bottom_row)

        # Note
        self._note_label = QLabel()
        self._note_label.setObjectName("note")
        layout.addWidget(self._note_label)

    def update_valuation(self, valuation: Valuation) -> None:
        """Update the widget with new valuation data."""
        # Name + base type
        self._name_label.setText(valuation.item_name)
        if valuation.base_type:
            self._base_label.setText(valuation.base_type)
            self._base_label.show()
        else:
            self._base_label.hide()

        # HR value
        if valuation.expected_hr is not None:
            self._hr_label.setText(f"{valuation.expected_hr:.3f} HR")
            self._rune_label.setText(valuation.expected_runes)
            self._hr_label.show()
            self._rune_label.show()
        else:
            self._hr_label.hide()
            self._rune_label.hide()

        # Suggested / quick sell
        if valuation.suggested_price_hr is not None:
            self._suggested_label.setText(
                f"List: {valuation.suggested_price_hr:.3f}"
            )
            self._suggested_label.show()
        else:
            self._suggested_label.hide()

        if valuation.quick_sell_hr is not None:
            self._quick_sell_label.setText(
                f"Quick: {valuation.quick_sell_hr:.3f}"
            )
            self._quick_sell_label.show()
        else:
            self._quick_sell_label.hide()

        # Roll quality bar
        pct = int(valuation.roll_quality * 100)
        self._roll_bar.setValue(pct)
        self._roll_bar.setFormat(f"{valuation.roll_label} ({pct}%)")
        roll_color = ROLL_COLORS.get(valuation.roll_label, COLORS["white"])
        self._roll_bar.setStyleSheet(
            f"QProgressBar::chunk {{ background-color: {roll_color}; border-radius: 2px; }}"
        )

        # Trade frequency
        gray = COLORS["gray"]
        if valuation.trade_frequency:
            freq_color = FREQUENCY_COLORS.get(
                valuation.trade_frequency, COLORS["white"]
            )
            self._frequency_label.setText(
                f"<span style='color:{gray}'>Trade:</span> "
                f"<span style='color:{freq_color}'>{valuation.trade_frequency}</span>"
            )
            self._frequency_label.show()
        else:
            self._frequency_label.hide()

        # Portability
        self._portability_label.setText(
            f"<span style='color:{gray}'>Port:</span> {valuation.portability}"
        )

        # Match confidence
        conf_pct = int(valuation.match_confidence * 100)
        self._confidence_label.setText(
            f"<span style='color:{gray}'>Match:</span> {conf_pct}%"
        )

        # Note
        if valuation.note:
            self._note_label.setText(valuation.note)
            self._note_label.show()
        else:
            self._note_label.hide()

        self.show()
        self.adjustSize()

    def clear_valuation(self) -> None:
        """Hide the widget when no item is being evaluated."""
        self.hide()
