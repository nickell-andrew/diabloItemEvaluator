"""OpenCV image preprocessing pipeline for OCR."""

from __future__ import annotations

import cv2
import numpy as np

from d2eval.recognition.item_model import ItemQuality, QUALITY_HSV_RANGES


def preprocess_for_ocr_legacy(
    tooltip_image: np.ndarray,
    upscale_factor: int = 3,
) -> np.ndarray:
    """Legacy preprocessor: grayscale → upscale → OTSU.

    Deprecated in favour of :func:`preprocess_for_ocr_v2` which uses
    luminance thresholding to reject background bleed-through.

    Pipeline:
    1. Convert to grayscale
    2. Upscale for better OCR on small text (3x default)
    3. OTSU threshold
    """
    if tooltip_image is None or tooltip_image.size == 0:
        return tooltip_image

    if len(tooltip_image.shape) == 3:
        gray = cv2.cvtColor(tooltip_image, cv2.COLOR_BGR2GRAY)
    else:
        gray = tooltip_image.copy()

    if upscale_factor > 1:
        gray = cv2.resize(
            gray,
            None,
            fx=upscale_factor,
            fy=upscale_factor,
            interpolation=cv2.INTER_CUBIC,
        )

    _, binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    return binary


# Minimum V (brightness) value for text pixels.  SET green is the
# dimmest quality colour at V=80; bleed-through tops out around V~70.
_TEXT_V_THRESHOLD = 79  # V >= 80 kept as foreground


def preprocess_for_ocr_v2(
    tooltip_image: np.ndarray,
    upscale_factor: int = 3,
) -> np.ndarray:
    """Luminance-based preprocessor for D2R tooltip OCR.

    Exploits the clean brightness gap in D2R tooltips:
      - Background: V < 40  (near-black)
      - Bleed-through: V ~40-70  (inventory art behind semi-transparent tooltip)
      - Text: V >= 80  (all quality colours)

    Pipeline:
    1. Build a brightness mask from the V (value) channel in HSV — pixels
       with V >= 80 are kept, everything else is zeroed out.  This
       eliminates the dark tooltip background *and* mid-brightness
       bleed-through from inventory art behind the semi-transparent panel.
    2. Apply the mask to a standard grayscale conversion of the image so
       that Tesseract still sees the smooth anti-aliased character edges
       it needs for accurate recognition.
    3. Upscale with bicubic interpolation (same as legacy).
    4. OTSU threshold on the masked grayscale — now bimodal (text vs
       clean black) so OTSU picks the right split every time.
    """
    if tooltip_image is None or tooltip_image.size == 0:
        return tooltip_image

    # Colour input — build V-channel mask then apply to grayscale
    if len(tooltip_image.shape) == 3:
        hsv = cv2.cvtColor(tooltip_image, cv2.COLOR_BGR2HSV)
        v_channel = hsv[:, :, 2]
        _, bright_mask = cv2.threshold(
            v_channel, _TEXT_V_THRESHOLD, 255, cv2.THRESH_BINARY,
        )
        gray = cv2.cvtColor(tooltip_image, cv2.COLOR_BGR2GRAY)
        gray = cv2.bitwise_and(gray, gray, mask=bright_mask)
    else:
        # Grayscale input — treat pixel values as brightness directly
        gray = tooltip_image.copy()
        _, bright_mask = cv2.threshold(
            gray, _TEXT_V_THRESHOLD, 255, cv2.THRESH_BINARY,
        )
        gray = cv2.bitwise_and(gray, gray, mask=bright_mask)

    # Upscale — bicubic preserves smooth anti-aliased character edges
    if upscale_factor > 1:
        gray = cv2.resize(
            gray,
            None,
            fx=upscale_factor,
            fy=upscale_factor,
            interpolation=cv2.INTER_CUBIC,
        )

    # OTSU on the pre-masked image — histogram is now cleanly bimodal
    # (black background vs bright text) so OTSU picks the right split
    _, binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)

    return binary


def preprocess_for_ocr(
    tooltip_image: np.ndarray,
    upscale_factor: int = 3,
) -> np.ndarray:
    """Preprocess a tooltip image for optimal OCR accuracy.

    Dispatches to :func:`preprocess_for_ocr_v2` (luminance-based).
    Use :func:`preprocess_for_ocr_legacy` for the old OTSU pipeline.
    """
    return preprocess_for_ocr_v2(tooltip_image, upscale_factor=upscale_factor)


def segment_text_lines(
    tooltip_image: np.ndarray,
) -> list[np.ndarray]:
    """Segment a tooltip image into individual text lines.

    Uses horizontal projection to find gaps between lines.
    Returns list of cropped line images.
    """
    if tooltip_image is None or tooltip_image.size == 0:
        return []

    # Convert to binary if needed
    if len(tooltip_image.shape) == 3:
        gray = cv2.cvtColor(tooltip_image, cv2.COLOR_BGR2GRAY)
    else:
        gray = tooltip_image

    # Threshold
    _, binary = cv2.threshold(gray, 40, 255, cv2.THRESH_BINARY)

    # Horizontal projection
    h_proj = np.sum(binary, axis=1)

    # Find line boundaries (transitions from low to high projection).
    # Scale threshold with image width — small images (low-res tooltips)
    # need a lower threshold to detect text lines.
    img_width = binary.shape[1]
    scale = max(3, min(10, img_width / 50))
    threshold = int(img_width * scale)  # Minimum pixel count to be "text"
    in_line = False
    lines = []
    line_start = 0

    for i, val in enumerate(h_proj):
        if val > threshold and not in_line:
            line_start = i
            in_line = True
        elif val <= threshold and in_line:
            if i - line_start > 5:  # Min line height
                lines.append((line_start, i))
            in_line = False

    if in_line and len(h_proj) - line_start > 5:
        lines.append((line_start, len(h_proj)))

    # Crop each line with small vertical padding
    cropped = []
    pad = 2
    for y_start, y_end in lines:
        y1 = max(0, y_start - pad)
        y2 = min(tooltip_image.shape[0], y_end + pad)
        line_img = tooltip_image[y1:y2, :]
        if line_img.size > 0:
            cropped.append(line_img)

    return cropped


def detect_quality_from_color(
    tooltip_image: np.ndarray,
    name_region_height: int = 40,
) -> ItemQuality:
    """Detect item quality by analyzing the color of the item name text.

    Finds the topmost quality-colored text line in the tooltip and
    determines quality from the dominant color. Falls back to sampling
    the top region if no quality-colored text is found.
    """
    if tooltip_image is None or tooltip_image.size == 0:
        return ItemQuality.UNKNOWN

    if len(tooltip_image.shape) != 3:
        return ItemQuality.UNKNOWN

    hsv = cv2.cvtColor(tooltip_image, cv2.COLOR_BGR2HSV)

    # Scale the name region height based on image size (baseline: 600px tall)
    img_h = tooltip_image.shape[0]
    scale = max(img_h / 600, 1.0)
    region_h = int(name_region_height * scale)

    # For each quality color, find the topmost row that has matching pixels
    # and count total pixels in that region. The item name is always the
    # topmost quality-colored text (gold/green/blue/yellow/orange).
    best_quality = ItemQuality.UNKNOWN
    best_top_row = img_h  # lower = higher in image
    best_count = 0

    for quality, (lower, upper) in QUALITY_HSV_RANGES.items():
        if quality == ItemQuality.NORMAL:
            # White text is stats, not the name — skip for name detection
            continue
        mask = cv2.inRange(hsv, np.array(lower), np.array(upper))
        rows_with_pixels = np.where(np.any(mask > 0, axis=1))[0]
        if len(rows_with_pixels) == 0:
            continue

        top_row = int(rows_with_pixels[0])
        # Sample a name-sized region starting from this top row
        sample_end = min(top_row + region_h, img_h)
        region_mask = mask[top_row:sample_end, :]
        count = int(np.count_nonzero(region_mask))

        # Use absolute minimum pixel count rather than percentage of area,
        # since the crop may be much wider than the actual text.
        min_pixels = max(50, int(region_h * 3))
        if count < min_pixels:
            continue

        # Prefer the quality whose text appears highest (topmost).
        # If two qualities have similar top positions (within tolerance),
        # prefer the one with more pixels (more confident match).
        row_tolerance = max(10, int(region_h * 0.5))
        if (top_row < best_top_row - row_tolerance or
                (abs(top_row - best_top_row) <= row_tolerance and count > best_count)):
            best_top_row = top_row
            best_count = count
            best_quality = quality

    if best_quality != ItemQuality.UNKNOWN:
        return best_quality

    # Fallback: sample the top portion of the image
    h = min(region_h, img_h)
    name_region = hsv[:h, :]

    for quality, (lower, upper) in QUALITY_HSV_RANGES.items():
        mask = cv2.inRange(name_region, np.array(lower), np.array(upper))
        count = int(np.count_nonzero(mask))
        if count > best_count:
            best_count = count
            best_quality = quality

    min_pixels = max(50, int(region_h * 3))
    if best_count < min_pixels:
        return ItemQuality.UNKNOWN

    return best_quality
