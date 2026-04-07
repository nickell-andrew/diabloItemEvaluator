"""Tooltip detection via text-first color and clustering analysis.

D2R tooltips have specific visual characteristics:
- Dark semi-transparent background (near-black)
- Colored text: gold (unique), green (set), blue (magic), yellow (rare),
  white (normal), red (unmet requirements), gray (UI hints)
- Rectangular shape with consistent padding
- Located near the cursor position

Detection strategy: find colored text pixels first, cluster them into
line groups, infer the tooltip bounding box, then validate the dark
background. This is robust to D2R's dark game UI which would otherwise
merge with the tooltip background.
"""

from __future__ import annotations

import logging

import cv2
import numpy as np

from d2eval.recognition.item_model import D2R_TEXT_HSV_RANGES, TooltipRegion

logger = logging.getLogger(__name__)

# Tooltip background: very dark, low saturation
TOOLTIP_BG_V_MAX = 40
TOOLTIP_BG_S_MAX = 50

# Tooltip size limits (at 1080p baseline)
MIN_TOOLTIP_WIDTH = 120
MIN_TOOLTIP_HEIGHT = 60
MAX_TOOLTIP_WIDTH = 900
MAX_TOOLTIP_HEIGHT = 700

# Minimum text cluster area (at 1080p) to be a tooltip candidate
MIN_TEXT_AREA = 1500

# Minimum dark background ratio within the padded bounding box.
# Set conservatively low because real game screenshots include inventory
# item sprites and UI elements alongside the tooltip text.
MIN_DARK_BG_RATIO = 0.25

# Morphological kernel sizes (at 1080p baseline)
HCLOSE_W = 25    # Horizontal close: connect characters within a line
HCLOSE_H = 3
VCLOSE_W = 5     # Vertical close: connect adjacent text lines
VCLOSE_H = 20
OPEN_K = 3       # Opening kernel to remove noise

# Padding around text bbox to include dark background border
PAD_X = 15
PAD_Y = 10


def detect_tooltip(frame: np.ndarray) -> TooltipRegion | None:
    """Detect a D2R tooltip in a screen frame using text-first approach.

    Args:
        frame: BGR numpy array of the screen capture.

    Returns:
        TooltipRegion if a tooltip is found, None otherwise.
    """
    if frame is None or frame.size == 0:
        return None

    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    h, w = frame.shape[:2]

    # Scale factors based on resolution (baseline: 1920x1080)
    scale = max(w / 1920, h / 1080, 1.0)
    scale_sq = scale * scale

    # Step 1: Build combined text color mask, filtered to only include
    # text-colored pixels that are near a dark background (tooltip context)
    text_mask = _build_text_mask(hsv)
    dark_mask = cv2.inRange(
        hsv,
        np.array([0, 0, 0]),
        np.array([180, TOOLTIP_BG_S_MAX, TOOLTIP_BG_V_MAX]),
    )
    text_mask = _filter_text_near_dark(text_mask, dark_mask, scale)

    # Step 2: Cluster text pixels into blobs via morphological ops
    candidates = _cluster_text_regions(text_mask, scale)
    if not candidates:
        return None

    # Step 3: Evaluate candidates - expand bbox and validate dark background
    best_tooltip = _select_best_candidate(candidates, hsv, text_mask, h, w, scale, scale_sq)
    if best_tooltip is None:
        return None

    bx, by, bw, bh = best_tooltip
    tooltip = TooltipRegion(x=bx, y=by, width=bw, height=bh)
    tooltip.image_hash = _compute_dhash(frame[by:by + bh, bx:bx + bw])

    return tooltip


def detect_all_tooltips(frame: np.ndarray) -> list[TooltipRegion]:
    """Detect all D2R tooltips in a frame (e.g. comparison mode).

    Returns list of TooltipRegion, sorted by area descending.
    """
    if frame is None or frame.size == 0:
        return []

    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    h, w = frame.shape[:2]
    scale = max(w / 1920, h / 1080, 1.0)
    scale_sq = scale * scale

    text_mask = _build_text_mask(hsv)
    dark_mask = cv2.inRange(
        hsv,
        np.array([0, 0, 0]),
        np.array([180, TOOLTIP_BG_S_MAX, TOOLTIP_BG_V_MAX]),
    )
    text_mask = _filter_text_near_dark(text_mask, dark_mask, scale)
    candidates = _cluster_text_regions(text_mask, scale)
    if not candidates:
        return []

    results = []
    for cx, cy, cw, ch, area in candidates:
        expanded = _expand_and_validate(cx, cy, cw, ch, hsv, text_mask, h, w, scale, scale_sq)
        if expanded is not None:
            bx, by, bw, bh = expanded
            tooltip = TooltipRegion(x=bx, y=by, width=bw, height=bh)
            tooltip.image_hash = _compute_dhash(frame[by:by + bh, bx:bx + bw])
            results.append(tooltip)

    results.sort(key=lambda t: t.area, reverse=True)
    return results


def _filter_text_near_dark(
    text_mask: np.ndarray, dark_mask: np.ndarray, scale: float,
) -> np.ndarray:
    """Keep only text pixels that are near dark (tooltip background) pixels.

    Dilates the dark mask to create a "near dark" zone, then ANDs with the
    text mask. This filters out colored pixels in bright game-world areas
    while keeping tooltip text that sits on a dark background.
    """
    # Dilate dark mask to create proximity zone (~20px at 1080p)
    k = max(3, int(20 * scale))
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (k, k))
    dark_zone = cv2.dilate(dark_mask, kernel)
    return cv2.bitwise_and(text_mask, dark_zone)


def _build_text_mask(hsv: np.ndarray) -> np.ndarray:
    """Create a binary mask of all D2R text-colored pixels."""
    combined = np.zeros(hsv.shape[:2], dtype=np.uint8)
    for lower, upper in D2R_TEXT_HSV_RANGES:
        mask = cv2.inRange(hsv, np.array(lower), np.array(upper))
        combined = cv2.bitwise_or(combined, mask)
    return combined


def _cluster_text_regions(
    text_mask: np.ndarray, scale: float,
) -> list[tuple[int, int, int, int, int]]:
    """Cluster text pixels into tooltip candidates via morphological ops.

    Returns list of (x, y, w, h, area) for each cluster above minimum size.
    """
    # Horizontal close: connect characters within a text line
    kw = max(3, int(HCLOSE_W * scale))
    kh = max(1, int(HCLOSE_H * scale))
    kernel_h = cv2.getStructuringElement(cv2.MORPH_RECT, (kw, kh))
    clustered = cv2.morphologyEx(text_mask, cv2.MORPH_CLOSE, kernel_h)

    # Vertical close: connect adjacent text lines into one blob
    kw = max(1, int(VCLOSE_W * scale))
    kh = max(3, int(VCLOSE_H * scale))
    kernel_v = cv2.getStructuringElement(cv2.MORPH_RECT, (kw, kh))
    clustered = cv2.morphologyEx(clustered, cv2.MORPH_CLOSE, kernel_v)

    # Opening to remove small noise
    k = max(1, int(OPEN_K * scale))
    kernel_open = cv2.getStructuringElement(cv2.MORPH_RECT, (k, k))
    clustered = cv2.morphologyEx(clustered, cv2.MORPH_OPEN, kernel_open)

    # Connected components
    num_labels, labels, stats, _ = cv2.connectedComponentsWithStats(clustered)

    min_area = int(MIN_TEXT_AREA * scale * scale)
    candidates = []
    for i in range(1, num_labels):  # skip background label 0
        x = stats[i, cv2.CC_STAT_LEFT]
        y = stats[i, cv2.CC_STAT_TOP]
        cw = stats[i, cv2.CC_STAT_WIDTH]
        ch = stats[i, cv2.CC_STAT_HEIGHT]
        area = stats[i, cv2.CC_STAT_AREA]

        if area < min_area:
            continue

        candidates.append((x, y, cw, ch, area))

    return candidates


def _expand_and_validate(
    cx: int, cy: int, cw: int, ch: int,
    hsv: np.ndarray, text_mask: np.ndarray,
    frame_h: int, frame_w: int,
    scale: float, scale_sq: float,
) -> tuple[int, int, int, int] | None:
    """Expand a text cluster bbox with padding, validate size and dark background.

    Returns (x, y, w, h) if valid, None otherwise.
    """
    # Size limits (scaled)
    min_tw = int(MIN_TOOLTIP_WIDTH * scale)
    min_th = int(MIN_TOOLTIP_HEIGHT * scale)
    max_tw = int(MAX_TOOLTIP_WIDTH * scale)
    max_th = int(MAX_TOOLTIP_HEIGHT * scale)

    # Add padding to include dark background border
    pad_x = int(PAD_X * scale)
    pad_y = int(PAD_Y * scale)
    bx = max(0, cx - pad_x)
    by = max(0, cy - pad_y)
    bw = min(frame_w - bx, cw + 2 * pad_x)
    bh = min(frame_h - by, ch + 2 * pad_y)

    # Size filtering
    if bw < min_tw or bh < min_th:
        return None
    if bw > max_tw or bh > max_th:
        return None

    # Aspect ratio (tooltips are wider than tall, or roughly square)
    aspect = bw / bh if bh > 0 else 0
    if aspect < 0.3 or aspect > 5.0:
        return None

    # Validate dark background: non-text pixels within bbox should be dark
    roi_hsv = hsv[by:by + bh, bx:bx + bw]
    roi_text = text_mask[by:by + bh, bx:bx + bw]

    # Dark pixel mask within the ROI
    dark_mask = cv2.inRange(
        roi_hsv,
        np.array([0, 0, 0]),
        np.array([180, TOOLTIP_BG_S_MAX, TOOLTIP_BG_V_MAX]),
    )

    # Non-text pixels
    non_text_mask = cv2.bitwise_not(roi_text)
    non_text_count = np.count_nonzero(non_text_mask)

    if non_text_count == 0:
        return None

    # Of the non-text pixels, how many are dark?
    dark_non_text = cv2.bitwise_and(dark_mask, non_text_mask)
    dark_ratio = np.count_nonzero(dark_non_text) / non_text_count

    if dark_ratio < MIN_DARK_BG_RATIO:
        return None

    return (bx, by, bw, bh)


def _select_best_candidate(
    candidates: list[tuple[int, int, int, int, int]],
    hsv: np.ndarray, text_mask: np.ndarray,
    frame_h: int, frame_w: int,
    scale: float, scale_sq: float,
) -> tuple[int, int, int, int] | None:
    """Select the best tooltip candidate from text clusters.

    Scores by text area * dark background ratio.
    """
    scored = []
    for cx, cy, cw, ch, area in candidates:
        expanded = _expand_and_validate(cx, cy, cw, ch, hsv, text_mask, frame_h, frame_w, scale, scale_sq)
        if expanded is not None:
            # Score: prefer larger text clusters
            scored.append((area, expanded))

    if not scored:
        return None

    scored.sort(key=lambda s: s[0], reverse=True)
    return scored[0][1]


def refine_tooltip_bounds(
    frame: np.ndarray, tooltip: TooltipRegion,
) -> TooltipRegion:
    """Refine the text-cluster bbox to the actual tooltip region.

    Uses two strategies:
    1. Find the largest dark contour within the region that contains text
    2. If that doesn't narrow it down (e.g. entire region is dark), use
       vertical text-line projection to find where tooltip text is concentrated

    Returns a refined TooltipRegion, or the original if refinement fails.
    """
    bx, by, bw, bh = tooltip.x, tooltip.y, tooltip.width, tooltip.height
    roi = frame[by:by + bh, bx:bx + bw]
    if roi.size == 0:
        return tooltip

    hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
    text_mask = _build_text_mask(hsv)

    # Strategy 1: find the best dark sub-contour
    dark_mask = cv2.inRange(
        hsv,
        np.array([0, 0, 0]),
        np.array([180, TOOLTIP_BG_S_MAX, TOOLTIP_BG_V_MAX]),
    )
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (15, 5))
    dark_closed = cv2.morphologyEx(dark_mask, cv2.MORPH_CLOSE, kernel)
    kernel_open = cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5))
    dark_closed = cv2.morphologyEx(dark_closed, cv2.MORPH_OPEN, kernel_open)

    contours, _ = cv2.findContours(dark_closed, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    best_score = 0
    best_rect = None
    for contour in contours:
        cx, cy, cw, ch = cv2.boundingRect(contour)
        if cw < 50 or ch < 30:
            continue
        text_count = int(np.count_nonzero(text_mask[cy:cy + ch, cx:cx + cw]))
        if text_count > best_score:
            best_score = text_count
            best_rect = (cx, cy, cw, ch)

    # Check if contour-based refinement actually narrowed the region
    if best_rect is not None and best_score >= 100:
        rx, ry, rw, rh = best_rect
        # Only use if it's meaningfully smaller than the original
        if rw * rh < bw * bh * 0.85:
            refined = TooltipRegion(x=bx + rx, y=by + ry, width=rw, height=rh)
            refined.image_hash = tooltip.image_hash
            return refined

    # Strategy 2: use vertical text density to find the tooltip region.
    # The tooltip has densely-packed text lines. Find the vertical range
    # with the highest concentration of text rows.
    h_proj = np.sum(text_mask > 0, axis=1)  # text pixels per row
    threshold = max(10, bw * 0.01)

    text_rows = np.where(h_proj > threshold)[0]
    if len(text_rows) < 5:
        return tooltip

    # Find contiguous runs of text rows (with gap tolerance)
    runs = []
    run_start = text_rows[0]
    prev = text_rows[0]
    gap_tolerance = max(8, bh // 20)
    for r in text_rows[1:]:
        if r - prev > gap_tolerance:
            runs.append((run_start, prev))
            run_start = r
        prev = r
    runs.append((run_start, prev))

    # Pick the run with the most total text pixels (not just longest span)
    best_run = max(runs, key=lambda r: int(np.sum(h_proj[r[0]:r[1] + 1])))
    y_start, y_end = best_run

    # Only refine vertically if it meaningfully shrinks the region
    if (y_end - y_start) >= bh * 0.8:
        return tooltip

    # Find horizontal extent within this vertical range.
    # Use dark-column density to isolate the tooltip rectangle —
    # the tooltip background is a contiguous block of dark columns,
    # while adjacent UI elements (inventory, character panel) are
    # brighter and don't have consistent dark columns.
    run_height = y_end - y_start + 1
    dark_region = dark_mask[y_start:y_end + 1, :]
    v_dark = np.sum(dark_region > 0, axis=0)  # dark pixels per column
    dark_col_threshold = run_height * 0.4  # column is "dark" if 40%+ rows are dark

    dark_cols = np.where(v_dark > dark_col_threshold)[0]
    if len(dark_cols) >= 20:
        # Find the widest contiguous run of dark columns
        col_runs = []
        col_run_start = int(dark_cols[0])
        col_prev = int(dark_cols[0])
        for c in dark_cols[1:]:
            c = int(c)
            if c - col_prev > 5:  # small gap tolerance
                col_runs.append((col_run_start, col_prev))
                col_run_start = c
            col_prev = c
        col_runs.append((col_run_start, col_prev))

        # Pick the widest dark column run that also contains text
        text_region = text_mask[y_start:y_end + 1, :]
        best_col_run = None
        best_col_score = 0
        for cs, ce in col_runs:
            width = ce - cs + 1
            if width < 80:
                continue
            text_in_run = int(np.count_nonzero(text_region[:, cs:ce + 1]))
            if text_in_run > best_col_score:
                best_col_score = text_in_run
                best_col_run = (cs, ce)

        if best_col_run is not None:
            x_start, x_end = best_col_run
        else:
            # Fallback: use full text extent
            v_proj = np.sum(text_region > 0, axis=0)
            text_cols = np.where(v_proj > 0)[0]
            if len(text_cols) == 0:
                return tooltip
            x_start = int(text_cols[0])
            x_end = int(text_cols[-1])
    else:
        # Not enough dark columns — fall back to text extent
        text_region = text_mask[y_start:y_end + 1, :]
        v_proj = np.sum(text_region > 0, axis=0)
        text_cols = np.where(v_proj > 0)[0]
        if len(text_cols) == 0:
            return tooltip
        x_start = int(text_cols[0])
        x_end = int(text_cols[-1])

    # Add padding
    pad = 15
    rx = max(0, x_start - pad)
    ry = max(0, y_start - pad)
    rw = min(bw - rx, (x_end - x_start) + 2 * pad)
    rh = min(bh - ry, (y_end - y_start) + 2 * pad)

    if rw < 80 or rh < 50:
        return tooltip

    refined = TooltipRegion(x=bx + rx, y=by + ry, width=rw, height=rh)
    refined.image_hash = tooltip.image_hash
    return refined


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
