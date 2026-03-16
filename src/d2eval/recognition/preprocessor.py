"""OpenCV image preprocessing pipeline for OCR."""

from __future__ import annotations

import cv2
import numpy as np

from d2eval.recognition.item_model import ItemQuality, QUALITY_HSV_RANGES


def preprocess_for_ocr(
    tooltip_image: np.ndarray,
    upscale_factor: int = 2,
) -> np.ndarray:
    """Preprocess a tooltip image for optimal OCR accuracy.

    Pipeline:
    1. Upscale for better OCR on small text
    2. Convert to grayscale
    3. Adaptive threshold to isolate text from dark background
    4. Noise removal
    """
    if tooltip_image is None or tooltip_image.size == 0:
        return tooltip_image

    img = tooltip_image.copy()

    # Step 1: Upscale
    if upscale_factor > 1:
        img = cv2.resize(
            img,
            None,
            fx=upscale_factor,
            fy=upscale_factor,
            interpolation=cv2.INTER_CUBIC,
        )

    # Step 2: Convert to grayscale
    if len(img.shape) == 3:
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    else:
        gray = img

    # Step 3: Invert (D2R has light text on dark background, OCR expects dark on light)
    # First enhance contrast
    gray = cv2.normalize(gray, None, 0, 255, cv2.NORM_MINMAX)

    # Step 4: Adaptive threshold
    binary = cv2.adaptiveThreshold(
        gray,
        255,
        cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
        cv2.THRESH_BINARY,
        blockSize=11,
        C=-5,  # Negative C to capture light text on dark
    )

    # Step 5: Light morphological cleanup to reduce noise
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (2, 2))
    binary = cv2.morphologyEx(binary, cv2.MORPH_CLOSE, kernel)

    return binary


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

    # Find line boundaries (transitions from low to high projection)
    threshold = binary.shape[1] * 10  # Minimum pixel count to be "text"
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
    """Detect item quality by analyzing the color of the first line (name).

    Samples the top portion of the tooltip and checks which D2R text
    color range has the most matching pixels.
    """
    if tooltip_image is None or tooltip_image.size == 0:
        return ItemQuality.UNKNOWN

    # Crop to just the name region (top of tooltip)
    h = min(name_region_height, tooltip_image.shape[0])
    name_region = tooltip_image[:h, :]

    if len(name_region.shape) != 3:
        return ItemQuality.UNKNOWN

    hsv = cv2.cvtColor(name_region, cv2.COLOR_BGR2HSV)

    best_quality = ItemQuality.UNKNOWN
    best_count = 0

    for quality, (lower, upper) in QUALITY_HSV_RANGES.items():
        mask = cv2.inRange(hsv, np.array(lower), np.array(upper))
        count = np.count_nonzero(mask)
        if count > best_count:
            best_count = count
            best_quality = quality

    # Need a minimum pixel count to be confident
    min_pixels = name_region.shape[0] * name_region.shape[1] * 0.02
    if best_count < min_pixels:
        return ItemQuality.UNKNOWN

    return best_quality
