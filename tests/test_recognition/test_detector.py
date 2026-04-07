"""Tests for tooltip detection."""

from __future__ import annotations

import numpy as np

from d2eval.recognition.detector import (
    _compute_dhash,
    detect_all_tooltips,
    detect_tooltip,
    dhash_distance,
    is_same_tooltip,
)


def _make_tooltip_frame(
    width: int = 1920,
    height: int = 1080,
    rect_x: int = 500,
    rect_y: int = 300,
    rect_w: int = 300,
    rect_h: int = 200,
    bg_color: tuple[int, int, int] = (100, 120, 80),
) -> np.ndarray:
    """Create a synthetic frame with a dark rectangle (simulating a tooltip)
    containing rendered text via cv2.putText for realistic stroke widths."""
    import cv2

    frame = np.full((height, width, 3), bg_color, dtype=np.uint8)

    # Dark tooltip rectangle
    frame[rect_y:rect_y + rect_h, rect_x:rect_x + rect_w] = (10, 10, 10)

    # Gold item name text (BGR: ~(0, 175, 212))
    cv2.putText(
        frame, "Grief Phase Blade",
        (rect_x + 30, rect_y + 30),
        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 175, 212), 1, cv2.LINE_AA,
    )

    # White stat text lines
    stat_lines = [
        "+35% Increased Attack Speed",
        "Damage +371",
        "Ignore Target Defense",
        "-25% Target Defense",
    ]
    for i, line in enumerate(stat_lines):
        y = rect_y + 55 + i * 22
        if y + 10 < rect_y + rect_h:
            cv2.putText(
                frame, line,
                (rect_x + 20, y),
                cv2.FONT_HERSHEY_SIMPLEX, 0.45, (200, 200, 200), 1, cv2.LINE_AA,
            )

    return frame


def test_detect_tooltip_with_dark_rect():
    """Test that a dark rectangle with colored text is detected as a tooltip."""
    frame = _make_tooltip_frame()
    tooltip = detect_tooltip(frame)
    assert tooltip is not None
    assert tooltip.width >= 200
    assert tooltip.height >= 100


def test_detect_tooltip_dark_on_dark():
    """Test detection when tooltip is on a dark game UI background.

    This is the critical case that the old dark-contour approach failed on:
    the tooltip sits on a dark inventory panel, so the backgrounds merge.
    The text-first approach should still detect the tooltip via colored text.
    """
    import cv2

    frame = np.full((1080, 1920, 3), (15, 15, 15), dtype=np.uint8)

    # Tooltip region (slightly darker than surroundings)
    tx, ty, tw, th = 600, 200, 350, 250
    frame[ty:ty + th, tx:tx + tw] = (5, 5, 5)

    # Gold item name
    cv2.putText(
        frame, "Grief Phase Blade",
        (tx + 40, ty + 30),
        cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 175, 212), 1, cv2.LINE_AA,
    )

    # White stat lines
    stat_lines = [
        "+35% Increased Attack Speed",
        "Damage +371",
        "Ignore Target Defense",
        "-25% Target Defense",
        "+41% Damage to Demons",
        "20% Deadly Strike",
    ]
    for i, line in enumerate(stat_lines):
        cv2.putText(
            frame, line,
            (tx + 30, ty + 55 + i * 22),
            cv2.FONT_HERSHEY_SIMPLEX, 0.45, (200, 200, 200), 1, cv2.LINE_AA,
        )

    # Red requirement lines
    for i, line in enumerate(["Required Dexterity: 136", "Required Level: 59"]):
        cv2.putText(
            frame, line,
            (tx + 30, ty + 195 + i * 22),
            cv2.FONT_HERSHEY_SIMPLEX, 0.45, (50, 50, 200), 1, cv2.LINE_AA,
        )

    tooltip = detect_tooltip(frame)
    assert tooltip is not None, "Failed to detect tooltip on dark background"
    assert tooltip.width >= 200
    assert tooltip.height >= 150


def test_detect_tooltip_no_tooltip():
    """Test that a uniform bright frame has no tooltip."""
    frame = np.full((1080, 1920, 3), (150, 150, 150), dtype=np.uint8)
    tooltip = detect_tooltip(frame)
    assert tooltip is None


def test_detect_tooltip_no_text_no_tooltip():
    """Test that a dark frame with no colored text has no tooltip."""
    frame = np.full((1080, 1920, 3), (20, 20, 20), dtype=np.uint8)
    tooltip = detect_tooltip(frame)
    assert tooltip is None


def test_detect_tooltip_empty_frame():
    """Test with empty/None frames."""
    assert detect_tooltip(None) is None
    assert detect_tooltip(np.array([])) is None


def test_detect_all_tooltips():
    """Test that detect_all_tooltips returns a list."""
    frame = _make_tooltip_frame()
    tooltips = detect_all_tooltips(frame)
    assert isinstance(tooltips, list)
    assert len(tooltips) >= 1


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
