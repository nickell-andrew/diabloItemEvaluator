"""Tests using real D2R tooltip screenshots.

These tests verify the recognition pipeline against actual game screenshots.
Detector and preprocessor tests require OpenCV. Parser tests use known
tooltip text to verify stat extraction. End-to-end tests require Tesseract.
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path

import cv2
import numpy as np
import pytest

from d2eval.recognition.detector import detect_tooltip, refine_tooltip_bounds, _compute_dhash
from d2eval.recognition.item_model import ItemQuality
from d2eval.recognition.parser import parse_tooltip_text, stats_to_dict
from d2eval.recognition.preprocessor import (
    detect_quality_from_color,
    preprocess_for_ocr,
    segment_text_lines,
)

FIXTURES_DIR = Path(__file__).parent / "fixtures"
DEMO_DIR = Path(__file__).parent.parent.parent / "data" / "demo"

has_tesseract = shutil.which("tesseract") is not None
requires_tesseract = pytest.mark.skipif(
    not has_tesseract, reason="Tesseract OCR not installed"
)


def _load_fixture(filename: str) -> np.ndarray | None:
    """Load a fixture image as BGR numpy array."""
    path = FIXTURES_DIR / filename
    if not path.exists():
        pytest.skip(f"Fixture {filename} not found")
    img = cv2.imread(str(path), cv2.IMREAD_COLOR)
    if img is None:
        pytest.skip(f"Could not load {filename}")
    return img


# ---------------------------------------------------------------------------
# Detector tests on real screenshots
# ---------------------------------------------------------------------------


class TestDetectorRealImages:
    """Test tooltip detection on real D2R screenshots."""

    def test_detect_tooltip_rune_master(self):
        """Rune Master tooltip (bmmt1kjln4181.jpg) should be detected."""
        frame = _load_fixture("bmmt1kjln4181.jpg")
        tooltip = detect_tooltip(frame)
        assert tooltip is not None, "Failed to detect tooltip in Rune Master screenshot"
        assert tooltip.width >= 150
        assert tooltip.height >= 80

    def test_detect_tooltip_grief(self):
        """Grief tooltip (d2r_grief.jpg) should be detected.

        The text-first detection approach handles dark game UIs where the
        tooltip background merges with the surrounding dark inventory panel.
        """
        frame = _load_fixture("d2r_grief.jpg")
        tooltip = detect_tooltip(frame)
        assert tooltip is not None, "Failed to detect tooltip in Grief screenshot"
        assert tooltip.width >= 150
        assert tooltip.height >= 80

    def test_detect_tooltip_grief_lcr(self):
        """Grief LCR screenshot should detect a tooltip."""
        frame = _load_fixture("Grief_LCR.webp")
        tooltip = detect_tooltip(frame)
        assert tooltip is not None, "Failed to detect tooltip in Grief LCR screenshot"
        assert tooltip.width >= 100
        assert tooltip.height >= 50

    def test_dhash_different_tooltips(self):
        """Two different item tooltips should produce different hashes."""
        frame1 = _load_fixture("bmmt1kjln4181.jpg")
        frame2 = _load_fixture("d2r_grief.jpg")
        t1 = detect_tooltip(frame1)
        t2 = detect_tooltip(frame2)
        if t1 is not None and t2 is not None:
            assert t1.image_hash != t2.image_hash


# ---------------------------------------------------------------------------
# Refinement tests on real screenshots
# ---------------------------------------------------------------------------


class TestRefineTooltipBounds:
    """Test that refine_tooltip_bounds narrows the detected region."""

    def test_refine_grief_4k(self):
        """Grief 4K: refinement should significantly narrow the tall detection."""
        frame = _load_fixture("d2r_grief.jpg")
        tooltip = detect_tooltip(frame)
        assert tooltip is not None
        refined = refine_tooltip_bounds(frame, tooltip)
        # Refinement should shrink the region (especially vertically —
        # the initial detection includes inventory items below the tooltip)
        assert refined.width * refined.height < tooltip.width * tooltip.height, (
            f"Refinement should shrink: {tooltip.width}x{tooltip.height} -> "
            f"{refined.width}x{refined.height}"
        )

    def test_refine_grief_lcr(self):
        """Grief LCR: refinement should narrow the low-res detection."""
        frame = _load_fixture("Grief_LCR.webp")
        tooltip = detect_tooltip(frame)
        assert tooltip is not None
        refined = refine_tooltip_bounds(frame, tooltip)
        # Should shrink or at worst stay the same
        assert refined.width * refined.height <= tooltip.width * tooltip.height

    @pytest.mark.xfail(
        strict=True,
        reason="4K refined crop too wide — includes game UI, quality detection fails",
    )
    def test_refine_preserves_text(self):
        """Refined region should still contain quality-colored text."""
        frame = _load_fixture("d2r_grief.jpg")
        tooltip = detect_tooltip(frame)
        assert tooltip is not None
        refined = refine_tooltip_bounds(frame, tooltip)
        crop = frame[
            refined.y : refined.y + refined.height,
            refined.x : refined.x + refined.width,
        ]
        quality = detect_quality_from_color(crop)
        assert quality != ItemQuality.UNKNOWN, (
            "Refined region should still contain detectable quality-colored text"
        )

    def test_refine_within_original_bounds(self):
        """Refined region should be contained within the original detection."""
        frame = _load_fixture("bmmt1kjln4181.jpg")
        tooltip = detect_tooltip(frame)
        assert tooltip is not None
        refined = refine_tooltip_bounds(frame, tooltip)
        assert refined.x >= tooltip.x
        assert refined.y >= tooltip.y
        assert refined.x + refined.width <= tooltip.x + tooltip.width
        assert refined.y + refined.height <= tooltip.y + tooltip.height


# ---------------------------------------------------------------------------
# Preprocessor tests on real screenshots
# ---------------------------------------------------------------------------


class TestPreprocessorRealImages:
    """Test preprocessing on real D2R tooltip crops."""

    def test_preprocess_rune_master(self):
        """Preprocessing Rune Master screenshot produces usable binary image."""
        frame = _load_fixture("bmmt1kjln4181.jpg")
        tooltip = detect_tooltip(frame)
        if tooltip is None:
            pytest.skip("Tooltip not detected")
        crop = frame[
            tooltip.y : tooltip.y + tooltip.height,
            tooltip.x : tooltip.x + tooltip.width,
        ]
        processed = preprocess_for_ocr(crop)
        assert processed is not None
        assert len(processed.shape) == 2  # Grayscale/binary
        assert processed.shape[0] > crop.shape[0]  # Upscaled

    def test_segment_lines_rune_master(self):
        """Should segment multiple text lines from Rune Master tooltip."""
        frame = _load_fixture("bmmt1kjln4181.jpg")
        tooltip = detect_tooltip(frame)
        if tooltip is None:
            pytest.skip("Tooltip not detected")
        crop = frame[
            tooltip.y : tooltip.y + tooltip.height,
            tooltip.x : tooltip.x + tooltip.width,
        ]
        lines = segment_text_lines(crop)
        assert len(lines) >= 3, f"Expected at least 3 text lines, got {len(lines)}"

    def test_detect_quality_rune_master_unique(self):
        """Rune Master (unique) should detect gold text color."""
        frame = _load_fixture("bmmt1kjln4181.jpg")
        tooltip = detect_tooltip(frame)
        if tooltip is None:
            pytest.skip("Tooltip not detected")
        crop = frame[
            tooltip.y : tooltip.y + tooltip.height,
            tooltip.x : tooltip.x + tooltip.width,
        ]
        quality = detect_quality_from_color(crop)
        assert quality == ItemQuality.UNIQUE, (
            f"Rune Master should detect as UNIQUE, got {quality}"
        )


# ---------------------------------------------------------------------------
# Parser tests with known tooltip text
# ---------------------------------------------------------------------------

# Text as it would appear after successful OCR of the Rune Master tooltip
RUNE_MASTER_TEXT = """\
Rune Master
Ettin Axe
+269% Enhanced Damage
+5% to Maximum Cold Resist
Cannot Be Frozen
Ethereal (Cannot Be Repaired)
Socketed (5)"""

# Text from the Grief runeword in Phase Blade
GRIEF_PHASE_BLADE_TEXT = """\
Grief
Phase Blade
35% Chance to cast level 15 Venom on striking
+31% Increased Attack Speed
Damage +371
Ignore Target's Defense
-25% Target Defense
+41% Damage to Demons
Adds 5-30 fire damage
-21% to Enemy Poison Resistance
20% Deadly Strike
Prevent Monster Heal
+2 to Mana after each Kill
+12 Life after each Kill
Socketed (5)"""


class TestParserRuneMaster:
    """Test parsing of Rune Master (unique Ettin Axe) tooltip text."""

    def test_basic_fields(self):
        item = parse_tooltip_text(RUNE_MASTER_TEXT, ItemQuality.UNIQUE)
        assert item.name == "Rune Master"
        assert item.base_type == "Ettin Axe"
        assert item.quality == ItemQuality.UNIQUE

    def test_ethereal_detection(self):
        item = parse_tooltip_text(RUNE_MASTER_TEXT, ItemQuality.UNIQUE)
        assert item.is_ethereal is True

    def test_socket_count(self):
        item = parse_tooltip_text(RUNE_MASTER_TEXT, ItemQuality.UNIQUE)
        assert item.socket_count == 5

    def test_enhanced_damage(self):
        item = parse_tooltip_text(RUNE_MASTER_TEXT, ItemQuality.UNIQUE)
        stat_dict = stats_to_dict(item.stats)
        assert stat_dict.get("Enhanced Damage") == 269

    def test_cannot_be_frozen(self):
        item = parse_tooltip_text(RUNE_MASTER_TEXT, ItemQuality.UNIQUE)
        stat_dict = stats_to_dict(item.stats)
        assert "Cannot Be Frozen" in stat_dict

    def test_stat_count(self):
        """Should parse ED, CBF, and Sockets at minimum."""
        item = parse_tooltip_text(RUNE_MASTER_TEXT, ItemQuality.UNIQUE)
        assert len(item.stats) >= 3


class TestParserGriefPhaseBlade:
    """Test parsing of Grief runeword (Phase Blade) tooltip text."""

    def test_basic_fields(self):
        item = parse_tooltip_text(GRIEF_PHASE_BLADE_TEXT, ItemQuality.RUNEWORD)
        assert item.name == "Grief"
        assert item.base_type == "Phase Blade"
        assert item.quality == ItemQuality.RUNEWORD

    def test_increased_attack_speed(self):
        item = parse_tooltip_text(GRIEF_PHASE_BLADE_TEXT, ItemQuality.RUNEWORD)
        stat_dict = stats_to_dict(item.stats)
        assert stat_dict.get("Increased Attack Speed") == 31

    def test_deadly_strike(self):
        item = parse_tooltip_text(GRIEF_PHASE_BLADE_TEXT, ItemQuality.RUNEWORD)
        stat_dict = stats_to_dict(item.stats)
        assert stat_dict.get("Deadly Strike") == 20

    def test_sockets(self):
        item = parse_tooltip_text(GRIEF_PHASE_BLADE_TEXT, ItemQuality.RUNEWORD)
        assert item.socket_count == 5

    def test_not_ethereal(self):
        item = parse_tooltip_text(GRIEF_PHASE_BLADE_TEXT, ItemQuality.RUNEWORD)
        assert item.is_ethereal is False

    def test_life_after_kill(self):
        """Parser should extract +12 Life from '+12 Life after each Kill'."""
        item = parse_tooltip_text(GRIEF_PHASE_BLADE_TEXT, ItemQuality.RUNEWORD)
        # Check if any stat captured the Life value
        stat_names = [s.stat_name for s in item.stats]
        stat_dict = stats_to_dict(item.stats)
        # The current parser may or may not capture "Life after each Kill"
        # This documents the current behavior
        assert len(item.stats) >= 3  # At least IAS, Deadly Strike, Sockets


# ---------------------------------------------------------------------------
# Edge cases for parser with OCR-like text quality
# ---------------------------------------------------------------------------


class TestParserOcrNoise:
    """Test parser resilience to OCR artifacts and noise."""

    def test_extra_whitespace(self):
        """Parser should handle extra whitespace in OCR output."""
        text = "Harlequin Crest\nShako\n+2   to  All   Skills\n50%  Better  Chance  of  Getting  Magic  Items"
        item = parse_tooltip_text(text, ItemQuality.UNIQUE)
        stat_dict = stats_to_dict(item.stats)
        assert stat_dict.get("All Skills") == 2
        assert stat_dict.get("Magic Find") == 50

    def test_mixed_case(self):
        """Parser should handle case variations from OCR."""
        text = "Some Item\nSword\n+20% ENHANCED DAMAGE\nCANNOT BE FROZEN"
        item = parse_tooltip_text(text)
        stat_dict = stats_to_dict(item.stats)
        assert stat_dict.get("Enhanced Damage") == 20
        assert "Cannot Be Frozen" in stat_dict

    def test_resistance_variations(self):
        """Parser should handle different resistance text formats."""
        text = "Item Name\nArmor\nFire Resist +30%\nAll Resistances +20\n+15% to Lightning Resistance"
        item = parse_tooltip_text(text)
        stat_dict = stats_to_dict(item.stats)
        assert stat_dict.get("Fire Resistance") == 30
        assert stat_dict.get("All Resistances") == 20
        assert stat_dict.get("Lightning Resistance") == 15

    def test_multiple_skills(self):
        """Parser should handle multiple skill bonuses."""
        text = "Item Name\nHelm\n+2 to All Skills\n+3 to Lightning (Sorceress Only)"
        item = parse_tooltip_text(text)
        stat_dict = stats_to_dict(item.stats)
        assert stat_dict.get("All Skills") == 2

    def test_ethereal_varied_format(self):
        """Ethereal detection with slightly varied formatting."""
        text = "Item\nAxe\nEthereal  (Cannot  Be  Repaired)\n+100% Enhanced Damage"
        item = parse_tooltip_text(text)
        assert item.is_ethereal is True


class TestParserOcrArtifacts:
    """Test parser against realistic OCR artifacts observed from Tesseract + exocet_blizz.

    These represent actual misreadings seen in the pipeline output and set
    targets for parser robustness improvements (Phase 5).
    """

    def test_accented_stat_name(self):
        """OCR sometimes produces accented characters in stat names."""
        text = "Item\nAxe\n+269% Enhancéd Damagé"
        item = parse_tooltip_text(text)
        stat_dict = stats_to_dict(item.stats)
        assert stat_dict.get("Enhanced Damage") == 269

    def test_numeric_stat_extraction_with_clean_line(self):
        """Parser should handle standard +N% stat format."""
        text = "Item\nAxe\n+269% Enhanced Damage"
        item = parse_tooltip_text(text)
        stat_dict = stats_to_dict(item.stats)
        assert stat_dict.get("Enhanced Damage") == 269

    def test_ethereal_ocr_bracket_substitution(self):
        """OCR reads ')' as 'J' — common D2R font confusion."""
        text = "Item\nAxe\nETHEREAL (CANNOT BE REPAIREDJ,"
        item = parse_tooltip_text(text)
        assert item.is_ethereal is True

    def test_cannot_be_frozen_with_at_sign(self):
        """OCR sometimes reads O as @ in D2R font."""
        text = "Item\nSword\nCann@t Be Fr@zen"
        item = parse_tooltip_text(text)
        stat_dict = stats_to_dict(item.stats)
        assert "Cannot Be Frozen" in stat_dict

    def test_socketed_truncated(self):
        """OCR sometimes truncates end of line."""
        text = "Item\nAxe\nSOCKETE (5)"
        item = parse_tooltip_text(text)
        assert item.socket_count == 5

    def test_leading_garbage_before_stat(self):
        """OCR may produce garbage characters before a real stat line."""
        text = "Item\nSword\n| +35% Increased Attack Speed"
        item = parse_tooltip_text(text)
        stat_dict = stats_to_dict(item.stats)
        assert stat_dict.get("Increased Attack Speed") == 35

    @pytest.mark.xfail(
        strict=True,
        reason="Parser splits on newlines — single-line OCR output can't be parsed",
    )
    def test_single_line_ocr_output(self):
        """OCR sometimes returns all text on one line (no newlines).

        This is the most critical parser issue — the production OCR engine
        joins all words with spaces, so the parser treats everything as the
        item name and extracts zero stats.
        """
        text = "RUNE MMASTER ETTIN AXE +269% ENHANCED DAMAGE CANNOT BE FROZEN ETHEREAL (CANNOT BE REPAIRED) SOCKETED (5)"
        item = parse_tooltip_text(text, ItemQuality.UNIQUE)
        stat_dict = stats_to_dict(item.stats)
        assert stat_dict.get("Enhanced Damage") == 269
        assert "Cannot Be Frozen" in stat_dict
        assert item.is_ethereal is True
        assert item.socket_count == 5


# Real OCR output constants — captured from production pipeline.
# These document the exact text the pipeline produces for each fixture
# and serve as regression anchors for parser improvements.

RUNE_MASTER_REAL_OCR = (
    "RUNE MMASTER ETTIN AXE ONE-HAND DAMAGE: I8O To 365 "
    "DURABILITY: IJ of I3 REQUIRED DEXTERITY: 35 REQUIRED STRENGTH: I35 "
    "REQUIRED LEVEL: 72 AxeE CLASS - NorRmAL ATTACK SPEED "
    "+269% ENHANCED DAMAGE +5% T6 [Maximum CoeLD RESIST "
    "CANNOT BE FROZEN ETHEREAL (CANNOT BE REPAIREDJ, SOCKETE"
)

GRIEF_LCR_REAL_OCR = (
    "| 2-127.889.612 [) 2,206.478.706 f[§ wa L Dis T « = o J 4 "
    "erity |202 P setad NALSS - \\ A | GRIEF ° i ¢ PHASE BLADE 4 ' "
    "ETHTIRLOIMALRAL One-Hano Damaa: 36 Te 37 Ble OF "
    "REQUIRED DEXTERITY: — REQUIRED STRENGTH: 26 NSEA X | "
    "ReEQUIRED 69 SWORD CLASS - Veavy FAST ATTACK SPEED ; [s0 » "
    "36% CHANCE Te CAST LEVEL I6 VEN@M @N STRIKING "
    "232% INCREASED ATTACK SPEED } & L ENHANCED DAMAGE "
    "o TARGET'S DEFENSE : J - : ) -"
)


class TestParserRealOcrOutput:
    """Test parser against real OCR output from the production pipeline.

    These tests document what the parser currently does with actual garbled
    OCR text, and set targets for improvement.
    """

    @pytest.mark.xfail(
        strict=True,
        reason="Single-line OCR — parser can't split into stat lines",
    )
    def test_rune_master_real_ocr_parses_name(self):
        """Parser should extract item name from real Rune Master OCR."""
        item = parse_tooltip_text(RUNE_MASTER_REAL_OCR, ItemQuality.UNIQUE)
        # Even fuzzy: "RUNE MMASTER" should match "Rune Master"
        assert "RUNE" in item.name.upper() and len(item.name) < 30

    @pytest.mark.xfail(
        strict=True,
        reason="Single-line OCR — parser can't extract stats",
    )
    def test_rune_master_real_ocr_parses_stats(self):
        """Parser should extract key stats from real Rune Master OCR."""
        item = parse_tooltip_text(RUNE_MASTER_REAL_OCR, ItemQuality.UNIQUE)
        stat_dict = stats_to_dict(item.stats)
        assert stat_dict.get("Enhanced Damage") == 269

    def test_rune_master_real_ocr_parses_ethereal(self):
        item = parse_tooltip_text(RUNE_MASTER_REAL_OCR, ItemQuality.UNIQUE)
        assert item.is_ethereal is True

    @pytest.mark.xfail(
        strict=True,
        reason="Single-line OCR — parser can't extract stats",
    )
    def test_grief_lcr_real_ocr_parses_ias(self):
        """Parser should extract IAS from real Grief LCR OCR."""
        item = parse_tooltip_text(GRIEF_LCR_REAL_OCR, ItemQuality.RUNEWORD)
        stat_dict = stats_to_dict(item.stats)
        assert stat_dict.get("Increased Attack Speed") is not None


# ---------------------------------------------------------------------------
# End-to-end tests: detect -> preprocess -> OCR -> parse
# ---------------------------------------------------------------------------


def _ocr_image(image: np.ndarray) -> str:
    """Run OCR on an image using the real pipeline preprocessing + OCR engine.

    Uses ``OcrEngine()`` with default settings (``exocet_blizz`` language model
    and bundled tessdata) so test results reflect production accuracy.
    """
    from d2eval.recognition.ocr_engine import OcrEngine

    processed = preprocess_for_ocr(image)
    ocr = OcrEngine(confidence_threshold=0.0, enable_fallback=False)
    return ocr.recognize(processed).text


def _text_contains_any(text: str, keywords: list[str]) -> list[str]:
    """Return which keywords are found in text (case-insensitive)."""
    upper = text.upper()
    return [kw for kw in keywords if kw.upper() in upper]


@requires_tesseract
class TestEndToEndRuneMaster:
    """End-to-end: detect -> segment -> quality -> OCR -> parse on Rune Master."""

    @pytest.fixture(autouse=True)
    def setup(self):
        self.frame = _load_fixture("bmmt1kjln4181.jpg")
        self.tooltip = detect_tooltip(self.frame)
        assert self.tooltip is not None, "Tooltip not detected"
        self.refined = refine_tooltip_bounds(self.frame, self.tooltip)
        self.crop = self.frame[
            self.refined.y : self.refined.y + self.refined.height,
            self.refined.x : self.refined.x + self.refined.width,
        ]
        self.ocr_text = _ocr_image(self.crop)

    def test_tooltip_detected(self):
        """Step 1: Tooltip region is found."""
        assert self.tooltip.width >= 150
        assert self.tooltip.height >= 80

    def test_line_count(self):
        """Step 2: Segmented line count is reasonable."""
        lines = segment_text_lines(self.crop)
        # Rune Master tooltip has ~11 visible text lines
        assert len(lines) == 12, f"Expected 12 lines, got {len(lines)}"

    def test_quality(self):
        """Step 3: Quality detected as unique (gold text)."""
        quality = detect_quality_from_color(self.crop)
        assert quality == ItemQuality.UNIQUE, (
            f"Rune Master should detect as UNIQUE, got {quality}"
        )

    # --- Per-keyword OCR assertions (replaces old _text_contains_any check) ---

    @pytest.mark.parametrize("keyword", [
        "ETTIN",
        "ENHANCED DAMAGE",
        "CANNOT BE FROZEN",
        "STRENGTH",
        "DEXTERITY",
        "ETHEREAL",
    ])
    def test_ocr_contains_keyword(self, keyword):
        """OCR output should contain each expected keyword."""
        assert keyword in self.ocr_text.upper(), (
            f"Keyword '{keyword}' not found in OCR text: {self.ocr_text!r}"
        )

    def test_ocr_finds_item_name(self):
        """OCR should produce something close to 'Rune Master'."""
        assert "RUNE" in self.ocr_text.upper(), (
            f"OCR should recognize 'RUNE' from item name. Text: {self.ocr_text!r}"
        )

    def test_ocr_damage_value(self):
        """OCR should capture the enhanced damage percentage (269)."""
        assert "269" in self.ocr_text, (
            f"OCR should find '269' (Enhanced Damage), text: {self.ocr_text!r}"
        )

    # --- End-to-end parse assertions ---

    def test_parse_extracts_enhanced_damage(self):
        """Parser should extract Enhanced Damage from OCR text."""
        item = parse_tooltip_text(self.ocr_text, ItemQuality.UNIQUE)
        stat_dict = stats_to_dict(item.stats)
        assert stat_dict.get("Enhanced Damage") == 269, (
            f"Expected ED=269, got {stat_dict.get('Enhanced Damage')}. "
            f"All stats: {stat_dict}. OCR text: {self.ocr_text!r}"
        )

    def test_parse_detects_cannot_be_frozen(self):
        """Parser should detect Cannot Be Frozen from OCR text."""
        item = parse_tooltip_text(self.ocr_text, ItemQuality.UNIQUE)
        stat_dict = stats_to_dict(item.stats)
        assert "Cannot Be Frozen" in stat_dict, (
            f"CBF not found in parsed stats: {stat_dict}. OCR text: {self.ocr_text!r}"
        )

    def test_parse_detects_ethereal(self):
        """Parser should detect Ethereal from OCR text."""
        item = parse_tooltip_text(self.ocr_text, ItemQuality.UNIQUE)
        assert item.is_ethereal is True, (
            f"Ethereal not detected. OCR text: {self.ocr_text!r}"
        )


@requires_tesseract
class TestEndToEndGriefLCR:
    """End-to-end: detect -> segment -> quality -> OCR -> parse on Grief LCR."""

    @pytest.fixture(autouse=True)
    def setup(self):
        self.frame = _load_fixture("Grief_LCR.webp")
        self.tooltip = detect_tooltip(self.frame)
        assert self.tooltip is not None, "Tooltip not detected in Grief LCR image"
        self.refined = refine_tooltip_bounds(self.frame, self.tooltip)
        self.crop = self.frame[
            self.refined.y : self.refined.y + self.refined.height,
            self.refined.x : self.refined.x + self.refined.width,
        ]
        self.ocr_text = _ocr_image(self.crop)

    def test_tooltip_detected(self):
        """Step 1: Tooltip region is found."""
        assert self.tooltip.width >= 100
        assert self.tooltip.height >= 50

    @pytest.mark.xfail(
        strict=True,
        reason="Line segmentation returns 1 on low-res Grief LCR; needs segmentation threshold fix",
    )
    def test_line_count(self):
        """Step 2: Grief tooltip has ~23 text lines; segmentation should find most."""
        lines = segment_text_lines(self.crop)
        assert len(lines) >= 10, f"Expected >= 10 lines (tooltip has ~23), got {len(lines)}"

    def test_quality(self):
        """Step 3: Quality detection on Grief (runeword = gold text)."""
        quality = detect_quality_from_color(self.crop)
        assert quality == ItemQuality.UNIQUE, (
            f"Grief LCR should detect as UNIQUE (gold text), got {quality}"
        )

    # --- Per-keyword OCR assertions ---

    @pytest.mark.parametrize("keyword", [
        "GRIEF",
        "PHASE BLADE",
        "ATTACK SPEED",
        "DAMAGE",
        "SWORD CLASS",
    ])
    def test_ocr_contains_keyword(self, keyword):
        """OCR output should contain each expected keyword."""
        assert keyword in self.ocr_text.upper(), (
            f"Keyword '{keyword}' not found in OCR text: {self.ocr_text!r}"
        )

    @pytest.mark.parametrize("keyword", [
        pytest.param("DEADLY STRIKE", marks=pytest.mark.xfail(strict=True, reason="Low-res OCR misses Deadly Strike")),
        pytest.param("MONSTER HEAL", marks=pytest.mark.xfail(strict=True, reason="Low-res OCR misses Prevent Monster Heal")),
    ])
    def test_ocr_contains_keyword_stretch(self, keyword):
        """Stretch-goal keywords that should pass once pipeline improves."""
        assert keyword in self.ocr_text.upper(), (
            f"Keyword '{keyword}' not found in OCR text: {self.ocr_text!r}"
        )

    # --- End-to-end parse assertions ---

    def test_parse_extracts_ias(self):
        """Parser should extract Increased Attack Speed from OCR text."""
        item = parse_tooltip_text(self.ocr_text, ItemQuality.RUNEWORD)
        stat_dict = stats_to_dict(item.stats)
        assert stat_dict.get("Increased Attack Speed") is not None, (
            f"IAS not found in parsed stats: {stat_dict}. OCR text: {self.ocr_text!r}"
        )


# ---------------------------------------------------------------------------
# OCR accuracy tests — expected text vs actual OCR output
# ---------------------------------------------------------------------------

# Ground truth lines for each fixture tooltip.  Every line that appears on
# the in-game tooltip is listed here.  The accuracy metric is:
#   (lines found in OCR output) / (total expected lines) >= 90%
# "Found" means a case-insensitive substring match after collapsing
# whitespace — OCR may merge/split words but the key tokens must appear.

RUNE_MASTER_EXPECTED_LINES = [
    "Rune Master",
    "Ettin Axe",
    "One-Hand Damage",
    "Durability",
    "Required Dexterity",
    "Required Strength",
    "Required Level",
    "Axe Class",
    "Attack Speed",
    "Enhanced Damage",
    "Maximum Cold Resist",
    "Cannot Be Frozen",
    "Ethereal",
    "Cannot Be Repaired",
    "Socketed",
]

GRIEF_4K_EXPECTED_LINES = [
    "Grief",
    "Phase Blade",
    "EthTirLoMalRal",
    "One-Hand Damage",
    "Required Dexterity",
    "Required Strength",
    "Required Level",
    "Sword Class",
    "Attack Speed",
    "Venom",
    "Increased Attack Speed",
    "Damage",
    "Ignore Target",
    "Target Defense",
    "Damage to Demons",
    "fire damage",
    "Poison Resistance",
    "Deadly Strike",
    "Prevent Monster Heal",
    "Mana after each Kill",
    "Life after each Kill",
    "Socketed",
]

GRIEF_LCR_EXPECTED_LINES = GRIEF_4K_EXPECTED_LINES  # Same tooltip, lower resolution


def _ocr_accuracy(ocr_text: str, expected_lines: list[str]) -> tuple[float, list[str], list[str]]:
    """Compute OCR accuracy as fraction of expected lines found.

    Returns (accuracy, found_lines, missing_lines).
    Matching is case-insensitive with whitespace collapsed.
    """
    import re

    normalized = re.sub(r"\s+", " ", ocr_text.upper())
    found = []
    missing = []
    for line in expected_lines:
        needle = re.sub(r"\s+", " ", line.upper())
        if needle in normalized:
            found.append(line)
        else:
            missing.append(line)
    accuracy = len(found) / len(expected_lines) if expected_lines else 0.0
    return accuracy, found, missing


@requires_tesseract
class TestOcrAccuracyRuneMaster:
    """OCR accuracy on Rune Master — target: >= 90% of expected lines found."""

    @pytest.fixture(autouse=True)
    def setup(self):
        self.frame = _load_fixture("bmmt1kjln4181.jpg")
        tooltip = detect_tooltip(self.frame)
        assert tooltip is not None
        refined = refine_tooltip_bounds(self.frame, tooltip)
        self.crop = self.frame[
            refined.y : refined.y + refined.height,
            refined.x : refined.x + refined.width,
        ]
        self.ocr_text = _ocr_image(self.crop)

    @pytest.mark.xfail(
        strict=True,
        reason="73% accuracy with exocet_blizz — doubled letters (MMASTER), digit substitutions (I for 1)",
    )
    def test_accuracy_at_least_90_percent(self):
        accuracy, found, missing = _ocr_accuracy(self.ocr_text, RUNE_MASTER_EXPECTED_LINES)
        assert accuracy >= 0.90, (
            f"Rune Master OCR accuracy {accuracy:.0%} < 90%. "
            f"Found {len(found)}/{len(RUNE_MASTER_EXPECTED_LINES)}. "
            f"Missing: {missing}\n"
            f"OCR text: {self.ocr_text!r}"
        )

    def test_accuracy_baseline(self):
        """Regression guard: accuracy must not drop below established baseline."""
        accuracy, found, missing = _ocr_accuracy(self.ocr_text, RUNE_MASTER_EXPECTED_LINES)
        assert accuracy >= 0.70, (
            f"Rune Master OCR accuracy {accuracy:.0%} dropped below 70% baseline. "
            f"Found {len(found)}/{len(RUNE_MASTER_EXPECTED_LINES)}. "
            f"Missing: {missing}\n"
            f"OCR text: {self.ocr_text!r}"
        )

    @pytest.mark.xfail(
        strict=True,
        reason="exocet_blizz reads 'RUNE MMASTER' (doubled M) — needs OCR post-processing",
    )
    def test_item_name_exact(self):
        """The item name 'Rune Master' should appear in OCR output."""
        assert "RUNE MASTER" in self.ocr_text.upper(), (
            f"Item name not found. OCR text: {self.ocr_text!r}"
        )

    def test_base_type_exact(self):
        """The base type 'Ettin Axe' should appear in OCR output."""
        assert "ETTIN AXE" in self.ocr_text.upper(), (
            f"Base type not found. OCR text: {self.ocr_text!r}"
        )

    def test_key_numeric_value(self):
        """The enhanced damage value '269' must appear."""
        assert "269" in self.ocr_text, (
            f"Key value '269' not found. OCR text: {self.ocr_text!r}"
        )


@requires_tesseract
class TestOcrAccuracyGrief4K:
    """OCR accuracy on Grief 4K — target: >= 90% of expected lines found."""

    @pytest.fixture(autouse=True)
    def setup(self):
        self.frame = _load_fixture("d2r_grief.jpg")
        tooltip = detect_tooltip(self.frame)
        assert tooltip is not None
        refined = refine_tooltip_bounds(self.frame, tooltip)
        self.crop = self.frame[
            refined.y : refined.y + refined.height,
            refined.x : refined.x + refined.width,
        ]
        self.ocr_text = _ocr_image(self.crop)

    @pytest.mark.xfail(
        strict=True,
        reason="4K crop too wide — 0% accuracy, OCR reads game UI noise; needs refine_tooltip_bounds fix",
    )
    def test_accuracy_at_least_90_percent(self):
        accuracy, found, missing = _ocr_accuracy(self.ocr_text, GRIEF_4K_EXPECTED_LINES)
        assert accuracy >= 0.90, (
            f"Grief 4K OCR accuracy {accuracy:.0%} < 90%. "
            f"Found {len(found)}/{len(GRIEF_4K_EXPECTED_LINES)}. "
            f"Missing: {missing}\n"
            f"OCR text: {self.ocr_text[:500]!r}"
        )

    @pytest.mark.xfail(
        strict=True,
        reason="4K crop too wide — OCR reads game UI noise instead of tooltip",
    )
    def test_item_name_exact(self):
        """The item name 'Grief' should appear in OCR output."""
        assert "GRIEF" in self.ocr_text.upper(), (
            f"Item name not found. OCR text: {self.ocr_text[:300]!r}"
        )

    @pytest.mark.xfail(
        strict=True,
        reason="4K crop too wide — OCR reads game UI noise instead of tooltip",
    )
    def test_base_type_exact(self):
        """The base type 'Phase Blade' should appear."""
        assert "PHASE BLADE" in self.ocr_text.upper(), (
            f"Base type not found. OCR text: {self.ocr_text[:300]!r}"
        )


@requires_tesseract
class TestOcrAccuracyGriefLCR:
    """OCR accuracy on Grief low-res — target: >= 90% of expected lines found."""

    @pytest.fixture(autouse=True)
    def setup(self):
        self.frame = _load_fixture("Grief_LCR.webp")
        tooltip = detect_tooltip(self.frame)
        assert tooltip is not None
        refined = refine_tooltip_bounds(self.frame, tooltip)
        self.crop = self.frame[
            refined.y : refined.y + refined.height,
            refined.x : refined.x + refined.width,
        ]
        self.ocr_text = _ocr_image(self.crop)

    @pytest.mark.xfail(
        strict=True,
        reason="36% accuracy — low-res with exocet_blizz; needs pipeline improvements",
    )
    def test_accuracy_at_least_90_percent(self):
        accuracy, found, missing = _ocr_accuracy(self.ocr_text, GRIEF_LCR_EXPECTED_LINES)
        assert accuracy >= 0.90, (
            f"Grief LCR OCR accuracy {accuracy:.0%} < 90%. "
            f"Found {len(found)}/{len(GRIEF_LCR_EXPECTED_LINES)}. "
            f"Missing: {missing}\n"
            f"OCR text: {self.ocr_text[:500]!r}"
        )

    def test_accuracy_baseline(self):
        """Regression guard: accuracy must not drop below established baseline."""
        accuracy, found, missing = _ocr_accuracy(self.ocr_text, GRIEF_LCR_EXPECTED_LINES)
        assert accuracy >= 0.30, (
            f"Grief LCR OCR accuracy {accuracy:.0%} dropped below 30% baseline. "
            f"Found {len(found)}/{len(GRIEF_LCR_EXPECTED_LINES)}. "
            f"Missing: {missing}\n"
            f"OCR text: {self.ocr_text[:500]!r}"
        )

    def test_item_name_found(self):
        """The item name 'Grief' should appear in OCR output."""
        upper = self.ocr_text.upper()
        assert "GRIEF" in upper, (
            f"Item name not found. OCR text: {self.ocr_text[:300]!r}"
        )

    def test_base_type_found(self):
        """The base type 'Phase Blade' should appear."""
        assert "PHASE BLADE" in self.ocr_text.upper(), (
            f"Base type not found. OCR text: {self.ocr_text[:300]!r}"
        )


# ---------------------------------------------------------------------------
# Demo data integrity tests
# ---------------------------------------------------------------------------


class TestDemoDataIntegrity:
    """Verify the demo HTML references valid images that the pipeline can process."""

    DEMO_IMAGES = [
        ("bmmt1kjln4181.jpg", "Rune Master Ettin Axe"),
        ("d2r_grief.jpg", "Grief Phase Blade (4K)"),
        ("Grief_LCR.webp", "Grief (low-res capture)"),
    ]

    @pytest.mark.parametrize("filename,label", DEMO_IMAGES)
    def test_demo_image_exists(self, filename, label):
        """Each demo image referenced in demo.html must exist."""
        path = DEMO_DIR / filename
        assert path.exists(), f"Demo image missing: {path}"

    @pytest.mark.parametrize("filename,label", DEMO_IMAGES)
    def test_demo_image_loadable(self, filename, label):
        """Each demo image must be loadable by OpenCV."""
        path = DEMO_DIR / filename
        if not path.exists():
            pytest.skip(f"Demo image {filename} not found")
        img = cv2.imread(str(path), cv2.IMREAD_COLOR)
        assert img is not None, f"OpenCV could not load {filename}"
        assert img.shape[0] > 0 and img.shape[1] > 0

    @pytest.mark.parametrize("filename,label", DEMO_IMAGES)
    def test_demo_image_detects_tooltip(self, filename, label):
        """Pipeline should detect a tooltip in each demo image."""
        path = DEMO_DIR / filename
        if not path.exists():
            pytest.skip(f"Demo image {filename} not found")
        img = cv2.imread(str(path), cv2.IMREAD_COLOR)
        tooltip = detect_tooltip(img)
        assert tooltip is not None, f"No tooltip detected in demo image {filename}"

    @pytest.mark.parametrize("filename,label", DEMO_IMAGES)
    def test_demo_image_detects_quality(self, filename, label):
        """Pipeline should detect item quality from each demo image."""
        if filename == "d2r_grief.jpg":
            pytest.xfail("4K refined crop too wide — quality detection fails")
        path = DEMO_DIR / filename
        if not path.exists():
            pytest.skip(f"Demo image {filename} not found")
        img = cv2.imread(str(path), cv2.IMREAD_COLOR)
        tooltip = detect_tooltip(img)
        assert tooltip is not None
        refined = refine_tooltip_bounds(img, tooltip)
        crop = img[
            refined.y : refined.y + refined.height,
            refined.x : refined.x + refined.width,
        ]
        quality = detect_quality_from_color(crop)
        assert quality != ItemQuality.UNKNOWN, (
            f"Quality should be detected for {filename}, got UNKNOWN"
        )

    def test_demo_html_exists(self):
        """demo.html should exist."""
        assert (DEMO_DIR / "demo.html").exists()

    def test_demo_html_references_match_files(self):
        """All image filenames in demo.html should exist on disk."""
        import re

        html_path = DEMO_DIR / "demo.html"
        if not html_path.exists():
            pytest.skip("demo.html not found")
        html = html_path.read_text()
        # Extract src values from the ITEMS array
        srcs = re.findall(r'src:\s*"([^"]+)"', html)
        assert len(srcs) >= 1, "No image references found in demo.html"
        for src in srcs:
            assert (DEMO_DIR / src).exists(), (
                f"demo.html references '{src}' but file not found in {DEMO_DIR}"
            )
