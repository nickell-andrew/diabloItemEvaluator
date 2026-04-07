"""Tests for image preprocessing."""

from __future__ import annotations

import numpy as np

from d2eval.recognition.item_model import ItemQuality
from d2eval.recognition.preprocessor import (
    detect_quality_from_color,
    preprocess_for_ocr,
    preprocess_for_ocr_legacy,
    preprocess_for_ocr_v2,
    segment_text_lines,
)


def test_preprocess_basic():
    """Test that preprocessing produces a binary image."""
    # Simulate a tooltip: dark background with some white text
    img = np.zeros((100, 200, 3), dtype=np.uint8)
    img[20:30, 30:170] = (200, 200, 200)  # White text line
    img[40:50, 30:150] = (200, 200, 200)  # Another line

    result = preprocess_for_ocr(img, upscale_factor=2)
    assert result is not None
    assert result.shape[0] == 200  # 2x upscale
    assert result.shape[1] == 400
    assert len(result.shape) == 2  # Grayscale/binary


def test_preprocess_empty():
    """Test with empty image."""
    empty = np.array([])
    result = preprocess_for_ocr(empty)
    assert result.size == 0


def test_segment_text_lines():
    """Test line segmentation on synthetic image."""
    # Create image with 3 lines of text
    img = np.zeros((120, 200, 3), dtype=np.uint8)
    img[10:25, 20:180] = (200, 200, 200)   # Line 1
    img[40:55, 20:160] = (200, 200, 200)   # Line 2
    img[70:85, 20:140] = (200, 200, 200)   # Line 3

    lines = segment_text_lines(img)
    assert len(lines) >= 2  # Should find at least 2 lines


def test_preprocess_v2_rejects_bleedthrough():
    """V2 pipeline rejects mid-brightness bleed-through (V~60) while keeping text (V>=80)."""
    img = np.zeros((100, 200, 3), dtype=np.uint8)
    # Bleed-through: BGR (60, 60, 60) → HSV V=60, below threshold
    img[20:80, 20:180] = (60, 60, 60)
    # Text pixels: BGR (200, 200, 200) → HSV V=200, above threshold
    img[40:50, 50:150] = (200, 200, 200)

    result = preprocess_for_ocr_v2(img, upscale_factor=1)
    # Bleed-through region (outside text) should be black
    assert result[25, 30] == 0, "Bleed-through pixel should be rejected"
    # Text region should be white
    assert result[45, 100] == 255, "Text pixel should be kept"


def test_preprocess_v2_keeps_dim_set_green():
    """V2 pipeline keeps SET green text at V=80 (the dimmest quality colour)."""
    img = np.zeros((100, 200, 3), dtype=np.uint8)
    # SET green in BGR: (0, 200, 0) → HSV H≈60, S=255, V=200
    # But test the boundary: a dim green with V=80
    # HSV (60, 200, 80) → BGR via OpenCV
    import cv2
    hsv_pixel = np.array([[[60, 200, 80]]], dtype=np.uint8)
    bgr_pixel = cv2.cvtColor(hsv_pixel, cv2.COLOR_HSV2BGR)
    img[20:30, 30:170] = bgr_pixel[0, 0]

    result = preprocess_for_ocr_v2(img, upscale_factor=1)
    assert result[25, 100] == 255, "Dim SET green at V=80 should survive threshold"


def test_preprocess_legacy_still_works():
    """Legacy OTSU pipeline still produces valid binary output."""
    img = np.zeros((100, 200, 3), dtype=np.uint8)
    img[20:30, 30:170] = (200, 200, 200)

    result = preprocess_for_ocr_legacy(img, upscale_factor=2)
    assert result is not None
    assert result.shape[0] == 200
    assert result.shape[1] == 400
    assert len(result.shape) == 2


def test_detect_quality_gold():
    """Test gold (unique) quality detection."""
    # Create image with gold-colored pixels in top region
    img = np.zeros((100, 200, 3), dtype=np.uint8)
    # Gold in BGR: approximately (0, 175, 212)
    img[5:20, 30:170] = (0, 175, 212)

    quality = detect_quality_from_color(img, name_region_height=30)
    assert quality == ItemQuality.UNIQUE


def test_detect_quality_green():
    """Test green (set) quality detection."""
    img = np.zeros((100, 200, 3), dtype=np.uint8)
    # Green in BGR: approximately (0, 200, 0)
    img[5:20, 30:170] = (0, 200, 0)

    quality = detect_quality_from_color(img, name_region_height=30)
    assert quality == ItemQuality.SET


def test_detect_quality_empty():
    """Test with empty image."""
    empty = np.array([])
    quality = detect_quality_from_color(empty)
    assert quality == ItemQuality.UNKNOWN
