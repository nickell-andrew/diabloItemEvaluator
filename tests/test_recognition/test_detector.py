"""Tests for tooltip detection."""

from __future__ import annotations

import numpy as np

from d2eval.recognition.detector import (
    _compute_dhash,
    detect_tooltip,
    dhash_distance,
    is_same_tooltip,
)


def _make_dark_rect_frame(
    width: int = 1920,
    height: int = 1080,
    rect_x: int = 500,
    rect_y: int = 300,
    rect_w: int = 300,
    rect_h: int = 200,
) -> np.ndarray:
    """Create a synthetic frame with a dark rectangle (simulating a tooltip)
    containing some colored text pixels."""
    # Light background (game scene)
    frame = np.full((height, width, 3), (100, 120, 80), dtype=np.uint8)

    # Dark tooltip rectangle
    frame[rect_y:rect_y + rect_h, rect_x:rect_x + rect_w] = (10, 10, 10)

    # Add some gold-colored text pixels inside the tooltip
    text_y = rect_y + 20
    for i in range(rect_w // 3):
        x = rect_x + 30 + i
        if x < rect_x + rect_w - 10:
            # Gold color in BGR: ~(0, 175, 212)
            frame[text_y:text_y + 12, x:x + 1] = (0, 175, 212)

    # Add more text lines
    for line_offset in [40, 60, 80, 100]:
        text_y = rect_y + line_offset
        if text_y + 10 < rect_y + rect_h:
            for i in range(rect_w // 4):
                x = rect_x + 20 + i
                if x < rect_x + rect_w - 10:
                    frame[text_y:text_y + 10, x:x + 1] = (200, 200, 200)  # White text

    return frame


def test_detect_tooltip_with_dark_rect():
    """Test that a dark rectangle with colored text is detected as a tooltip."""
    frame = _make_dark_rect_frame()
    tooltip = detect_tooltip(frame)
    assert tooltip is not None
    assert tooltip.width >= 200
    assert tooltip.height >= 100


def test_detect_tooltip_no_tooltip():
    """Test that a uniform bright frame has no tooltip."""
    frame = np.full((1080, 1920, 3), (150, 150, 150), dtype=np.uint8)
    tooltip = detect_tooltip(frame)
    assert tooltip is None


def test_detect_tooltip_empty_frame():
    """Test with empty/None frames."""
    assert detect_tooltip(None) is None
    assert detect_tooltip(np.array([])) is None


def test_dhash_identical():
    """Test that identical images produce the same hash."""
    img = np.random.randint(0, 255, (100, 100, 3), dtype=np.uint8)
    h1 = _compute_dhash(img)
    h2 = _compute_dhash(img)
    assert h1 == h2
    assert dhash_distance(h1, h2) == 0


def test_dhash_different():
    """Test that very different images produce different hashes."""
    np.random.seed(42)
    img1 = np.random.randint(0, 128, (100, 100, 3), dtype=np.uint8)
    img2 = np.random.randint(128, 255, (100, 100, 3), dtype=np.uint8)
    h1 = _compute_dhash(img1)
    h2 = _compute_dhash(img2)
    assert h1 != 0 and h2 != 0
    assert dhash_distance(h1, h2) > 5


def test_is_same_tooltip():
    """Test tooltip deduplication."""
    img = np.random.randint(0, 255, (100, 100, 3), dtype=np.uint8)
    h1 = _compute_dhash(img)
    # Slightly modified image
    img2 = img.copy()
    img2[0, 0] = [0, 0, 0]
    h2 = _compute_dhash(img2)
    assert is_same_tooltip(h1, h2)

    # Zero hashes should not match
    assert not is_same_tooltip(0, h1)
    assert not is_same_tooltip(h1, 0)
