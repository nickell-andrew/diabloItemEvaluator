"""Tests for RecognitionPipeline.process_frame() — the full production pipeline.

These tests exercise the complete chain: detect → refine → quality → preprocess
→ OCR → parse → valuate, verifying that all stages integrate correctly.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import cv2
import numpy as np
import pytest

from d2eval.recognition.item_model import ItemQuality
from d2eval.recognition.pipeline import PipelineResult, RecognitionPipeline

FIXTURES_DIR = Path(__file__).parent / "fixtures"

has_tesseract = shutil.which("tesseract") is not None
requires_tesseract = pytest.mark.skipif(
    not has_tesseract, reason="Tesseract OCR not installed"
)


def _load_fixture(filename: str) -> np.ndarray:
    """Load a fixture image as BGR numpy array."""
    path = FIXTURES_DIR / filename
    if not path.exists():
        pytest.skip(f"Fixture {filename} not found")
    img = cv2.imread(str(path), cv2.IMREAD_COLOR)
    if img is None:
        pytest.skip(f"Could not load {filename}")
    return img


EXPECTED_TIMING_KEYS = {"detect", "refine", "quality", "preprocess", "ocr", "parse", "valuate", "total"}


@requires_tesseract
class TestPipelineRuneMaster:
    """Full pipeline test on Rune Master (unique Ettin Axe) screenshot."""

    @pytest.fixture(autouse=True)
    def setup(self, seeded_db):
        self.pipeline = RecognitionPipeline(conn=seeded_db)
        self.frame = _load_fixture("bmmt1kjln4181.jpg")
        self.result = self.pipeline.process_frame(self.frame)

    def test_returns_pipeline_result(self):
        assert self.result is not None
        assert isinstance(self.result, PipelineResult)

    def test_item_has_name(self):
        """Pipeline should produce a non-empty item name."""
        assert self.result.item.name, "Item name should not be empty"

    def test_item_quality(self):
        assert self.result.item.quality == ItemQuality.UNIQUE

    def test_ocr_text_not_empty(self):
        assert self.result.ocr_text, "OCR text should not be empty"

    def test_ocr_text_contains_key_terms(self):
        """OCR text should contain recognizable Rune Master content."""
        upper = self.result.ocr_text.upper()
        assert "ETTIN" in upper
        assert "ENHANCED DAMAGE" in upper

    def test_timings_complete(self):
        """All pipeline stages should report timing."""
        assert self.result.timings is not None
        assert EXPECTED_TIMING_KEYS.issubset(self.result.timings.keys()), (
            f"Missing timing keys: {EXPECTED_TIMING_KEYS - self.result.timings.keys()}"
        )

    def test_performance_guard(self):
        """Pipeline should complete within 5 seconds per frame."""
        assert self.result.timings["total"] < 5.0, (
            f"Pipeline took {self.result.timings['total']:.2f}s — too slow"
        )

    def test_tooltip_region(self):
        assert self.result.tooltip is not None
        assert self.result.tooltip.width > 0
        assert self.result.tooltip.height > 0


@requires_tesseract
class TestPipelineGriefLCR:
    """Full pipeline test on Grief (low-res) screenshot."""

    @pytest.fixture(autouse=True)
    def setup(self, seeded_db):
        self.pipeline = RecognitionPipeline(conn=seeded_db)
        self.frame = _load_fixture("Grief_LCR.webp")
        self.result = self.pipeline.process_frame(self.frame)

    def test_returns_pipeline_result(self):
        assert self.result is not None
        assert isinstance(self.result, PipelineResult)

    def test_item_quality(self):
        """Grief runeword shows gold text — quality should be UNIQUE."""
        assert self.result.item.quality == ItemQuality.UNIQUE

    def test_ocr_text_contains_grief(self):
        assert "GRIEF" in self.result.ocr_text.upper()

    def test_timings_complete(self):
        assert self.result.timings is not None
        assert EXPECTED_TIMING_KEYS.issubset(self.result.timings.keys())


@requires_tesseract
class TestPipelineDeduplication:
    """Test that processing the same frame twice returns cached result."""

    @pytest.fixture(autouse=True)
    def setup(self, seeded_db):
        self.pipeline = RecognitionPipeline(conn=seeded_db)

    def test_same_frame_returns_cached(self):
        frame = _load_fixture("bmmt1kjln4181.jpg")
        result1 = self.pipeline.process_frame(frame)
        result2 = self.pipeline.process_frame(frame)
        assert result1 is not None
        # Second call should return the same cached result
        assert result2 is result1

    def test_different_frame_returns_new_result(self):
        frame1 = _load_fixture("bmmt1kjln4181.jpg")
        frame2 = _load_fixture("Grief_LCR.webp")
        result1 = self.pipeline.process_frame(frame1)
        result2 = self.pipeline.process_frame(frame2)
        assert result1 is not None
        assert result2 is not None
        assert result1 is not result2


@requires_tesseract
class TestPipelineNoTooltip:
    """Test pipeline with an image that has no tooltip."""

    @pytest.fixture(autouse=True)
    def setup(self, seeded_db):
        self.pipeline = RecognitionPipeline(conn=seeded_db)

    def test_bright_image_returns_none(self):
        """A plain bright image should produce no result."""
        frame = np.full((1080, 1920, 3), 200, dtype=np.uint8)
        result = self.pipeline.process_frame(frame)
        assert result is None

    def test_dark_image_no_text_returns_none(self):
        """A dark image with no colored text should produce no result."""
        frame = np.full((1080, 1920, 3), 20, dtype=np.uint8)
        result = self.pipeline.process_frame(frame)
        assert result is None
