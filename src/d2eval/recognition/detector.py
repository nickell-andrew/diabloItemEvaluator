"""Tooltip detection via OpenCV color and contour analysis.

D2R tooltips have specific visual characteristics:
- Dark semi-transparent background (near-black)
- Colored text: gold (unique), green (set), blue (magic), yellow (rare), white (normal)
- Rectangular shape with consistent padding
- Located near the cursor position
"""

from __future__ import annotations

import logging

import cv2
import numpy as np

from d2eval.recognition.item_model import TooltipRegion

logger = logging.getLogger(__name__)

# Tooltip background: very dark, low saturation
TOOLTIP_BG_V_MAX = 40       # Max brightness for tooltip background
TOOLTIP_BG_S_MAX = 50       # Max saturation for tooltip background

# Minimum tooltip dimensions (at 1080p)
MIN_TOOLTIP_WIDTH = 150
MIN_TOOLTIP_HEIGHT = 80
MAX_TOOLTIP_WIDTH = 800
MAX_TOOLTIP_HEIGHT = 600

# Minimum ratio of dark pixels within a candidate region
MIN_DARK_RATIO = 0.50

# D2R text colors in HSV for validation
# Gold (unique): H ~20-30, high S, high V
# Green (set): H ~50-75, high S, medium V
# Blue (magic): H ~100-120, high S, high V
TEXT_COLOR_RANGES = [
    ((15, 80, 150), (35, 255, 255)),    # Gold/unique
    ((35, 60, 80), (85, 255, 255)),     # Green/set
    ((100, 60, 120), (130, 255, 255)),  # Blue/magic
    ((20, 60, 180), (35, 255, 255)),    # Yellow/rare
    ((0, 0, 180), (180, 30, 255)),      # White/grey/normal
]


def detect_tooltip(frame: np.ndarray) -> TooltipRegion | None:
    """Detect a D2R tooltip in a screen frame.

    Args:
        frame: BGR numpy array of the screen capture.

    Returns:
        TooltipRegion if a tooltip is found, None otherwise.
    """
    if frame is None or frame.size == 0:
        return None

    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    h, w = frame.shape[:2]

    # Scale tooltip size limits based on resolution (baseline: 1920x1080)
    scale = max(w / 1920, h / 1080, 1.0)
    min_tw = int(MIN_TOOLTIP_WIDTH * scale)
    min_th = int(MIN_TOOLTIP_HEIGHT * scale)
    max_tw = int(MAX_TOOLTIP_WIDTH * scale)
    max_th = int(MAX_TOOLTIP_HEIGHT * scale)

    # Step 1: Create dark region mask (tooltip background)
    dark_mask = cv2.inRange(
        hsv,
        np.array([0, 0, 0]),
        np.array([180, TOOLTIP_BG_S_MAX, TOOLTIP_BG_V_MAX]),
    )

    # Step 2: Morphological operations to clean up and connect regions
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (15, 5))
    dark_mask = cv2.morphologyEx(dark_mask, cv2.MORPH_CLOSE, kernel)
    kernel_erode = cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5))
    dark_mask = cv2.morphologyEx(dark_mask, cv2.MORPH_OPEN, kernel_erode)

    # Step 3: Find contours of dark regions
    contours, _ = cv2.findContours(dark_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return None

    # Step 4: Filter candidates by size and shape
    candidates = []
    for contour in contours:
        x, y, cw, ch = cv2.boundingRect(contour)

        # Size filtering (scaled to resolution)
        if cw < min_tw or ch < min_th:
            continue
        if cw > max_tw or ch > max_th:
            continue

        # Aspect ratio filtering - tooltips are wider than tall usually
        aspect = cw / ch if ch > 0 else 0
        if aspect < 0.3 or aspect > 5.0:
            continue

        # Check dark pixel ratio within bounding box
        roi_mask = dark_mask[y:y + ch, x:x + cw]
        dark_ratio = np.count_nonzero(roi_mask) / (cw * ch) if (cw * ch) > 0 else 0
        if dark_ratio < MIN_DARK_RATIO:
            continue

        # Step 5: Validate that the region contains D2R-colored text
        roi_hsv = hsv[y:y + ch, x:x + cw]
        text_pixel_count = _count_text_pixels(roi_hsv)
        text_ratio = text_pixel_count / (cw * ch) if (cw * ch) > 0 else 0

        # Tooltips should have some colored text (but not too much - it's mostly background)
        if text_ratio < 0.02 or text_ratio > 0.50:
            continue

        # Score: prefer larger regions with more text
        score = (cw * ch) * text_ratio
        candidates.append((score, x, y, cw, ch))

    if not candidates:
        return None

    # Return the best candidate
    candidates.sort(key=lambda c: c[0], reverse=True)
    _, bx, by, bw, bh = candidates[0]

    # Add small padding
    pad = 5
    bx = max(0, bx - pad)
    by = max(0, by - pad)
    bw = min(w - bx, bw + 2 * pad)
    bh = min(h - by, bh + 2 * pad)

    tooltip = TooltipRegion(x=bx, y=by, width=bw, height=bh)
    tooltip.image_hash = _compute_dhash(frame[by:by + bh, bx:bx + bw])

    return tooltip


def _count_text_pixels(roi_hsv: np.ndarray) -> int:
    """Count pixels matching D2R text colors in an HSV ROI."""
    total = 0
    for lower, upper in TEXT_COLOR_RANGES:
        mask = cv2.inRange(roi_hsv, np.array(lower), np.array(upper))
        total += np.count_nonzero(mask)
    return total


def _compute_dhash(image: np.ndarray, hash_size: int = 8) -> int:
    """Compute a 64-bit difference hash for image deduplication.

    Resizes the image to (hash_size+1) x hash_size, then compares
    adjacent pixel intensities to create a binary hash.
    """
    if image is None or image.size == 0:
        return 0

    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if len(image.shape) == 3 else image
    resized = cv2.resize(gray, (hash_size + 1, hash_size))

    # Compute horizontal gradient
    diff = resized[:, 1:] > resized[:, :-1]

    # Pack into integer
    hash_val = 0
    for bit in diff.flatten():
        hash_val = (hash_val << 1) | int(bit)
    return hash_val


def dhash_distance(hash1: int, hash2: int) -> int:
    """Compute Hamming distance between two dHash values."""
    xor = hash1 ^ hash2
    distance = 0
    while xor:
        distance += 1
        xor &= xor - 1
    return distance


def is_same_tooltip(hash1: int, hash2: int, threshold: int = 5) -> bool:
    """Check if two tooltip hashes represent the same tooltip."""
    if hash1 == 0 or hash2 == 0:
        return False
    return dhash_distance(hash1, hash2) <= threshold
