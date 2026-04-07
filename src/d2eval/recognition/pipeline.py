"""Full recognition pipeline: capture -> detect -> OCR -> parse -> valuate."""

from __future__ import annotations

import logging
import sqlite3
import time
from dataclasses import dataclass
from typing import Callable

import numpy as np

from d2eval.recognition.capture import ScreenCapture
from d2eval.recognition.detector import detect_tooltip, is_same_tooltip, refine_tooltip_bounds
from d2eval.recognition.item_model import RecognizedItem, TooltipRegion
from d2eval.recognition.ocr_engine import OcrEngine
from d2eval.recognition.parser import parse_tooltip_text, stats_to_dict
from d2eval.recognition.preprocessor import (
    detect_quality_from_color,
    preprocess_for_ocr,
)
from d2eval.valuation.engine import Valuation, valuate_item

logger = logging.getLogger(__name__)


@dataclass
class PipelineResult:
    """Result from the full recognition pipeline."""
    item: RecognizedItem
    valuation: Valuation | None
    tooltip: TooltipRegion
    ocr_text: str | None = None
    screenshot_hash: str | None = None
    timings: dict[str, float] | None = None


class RecognitionPipeline:
    """Orchestrates the full item recognition and valuation pipeline.

    Runs in the capture thread. Each frame goes through:
    1. Tooltip detection (OpenCV)
    2. Deduplication (dHash comparison)
    3. Preprocessing (upscale, threshold)
    4. OCR (Tesseract + fallback)
    5. Parsing (regex extraction)
    6. Valuation (DB lookup + roll evaluation)
    """

    def __init__(
        self,
        conn: sqlite3.Connection,
        economy: str = "Ladder SC",
        ocr_lang: str = "exocet_blizz",
        ocr_confidence_threshold: float = 70.0,
        tessdata_dir: str = "",
    ):
        self.conn = conn
        self.economy = economy
        self._ocr = OcrEngine(
            tesseract_lang=ocr_lang,
            confidence_threshold=ocr_confidence_threshold,
            tessdata_dir=tessdata_dir,
        )
        self._last_tooltip_hash: int = 0
        self._last_result: PipelineResult | None = None

    def process_frame(self, frame: np.ndarray) -> PipelineResult | None:
        """Process a single screen frame through the full pipeline.

        Returns PipelineResult if a new tooltip was detected and processed,
        or the cached result if the tooltip hasn't changed.
        Returns None if no tooltip is visible.
        """
        timings: dict[str, float] = {}

        # Step 1: Detect tooltip
        t0 = time.perf_counter()
        tooltip = detect_tooltip(frame)
        timings["detect"] = time.perf_counter() - t0

        if tooltip is None:
            self._last_tooltip_hash = 0
            self._last_result = None
            return None

        # Step 2: Deduplication - skip if same tooltip as last frame
        if is_same_tooltip(tooltip.image_hash, self._last_tooltip_hash):
            return self._last_result

        self._last_tooltip_hash = tooltip.image_hash
        logger.debug("New tooltip detected at (%d, %d) %dx%d",
                      tooltip.x, tooltip.y, tooltip.width, tooltip.height)

        # Step 3: Refine tooltip bounds to the actual dark rectangle
        # (text-first detection may capture a broad area with nearby UI text)
        t0 = time.perf_counter()
        refined = refine_tooltip_bounds(frame, tooltip)
        timings["refine"] = time.perf_counter() - t0

        refined_img = frame[
            refined.y : refined.y + refined.height,
            refined.x : refined.x + refined.width,
        ]

        # Step 4: Detect quality from color (using refined crop)
        t0 = time.perf_counter()
        quality = detect_quality_from_color(refined_img)
        timings["quality"] = time.perf_counter() - t0

        # Step 5: Preprocess for OCR (using refined crop)
        t0 = time.perf_counter()
        processed = preprocess_for_ocr(refined_img)
        timings["preprocess"] = time.perf_counter() - t0

        # Step 6: OCR
        t0 = time.perf_counter()
        ocr_result = self._ocr.recognize(processed)
        timings["ocr"] = time.perf_counter() - t0

        if not ocr_result.text:
            return None

        logger.debug("OCR result (%.0f%% conf, %s): %s",
                      ocr_result.confidence, ocr_result.engine,
                      ocr_result.text[:100])

        # Step 7: Parse
        t0 = time.perf_counter()
        item = parse_tooltip_text(ocr_result.text, quality)
        item.confidence = ocr_result.confidence
        item.bbox = tooltip.bbox
        timings["parse"] = time.perf_counter() - t0

        # Step 8: Valuate
        t0 = time.perf_counter()
        stat_dict = stats_to_dict(item.stats) if item.stats else None
        valuation = valuate_item(
            recognized_name=item.name,
            recognized_stats=stat_dict,
            conn=self.conn,
            economy=self.economy,
        )
        timings["valuate"] = time.perf_counter() - t0

        total = sum(timings.values())
        timings["total"] = total
        logger.debug("Pipeline timings: %s (total: %.0fms)",
                      ", ".join(f"{k}={v*1000:.0f}ms" for k, v in timings.items() if k != "total"),
                      total * 1000)

        result = PipelineResult(
            item=item,
            valuation=valuation,
            tooltip=tooltip,
            ocr_text=ocr_result.text,
            screenshot_hash=str(tooltip.image_hash),
            timings=timings,
        )
        self._last_result = result
        return result


class RecognitionThread:
    """Manages the capture loop and recognition pipeline in a thread."""

    def __init__(
        self,
        conn: sqlite3.Connection,
        economy: str = "Ladder SC",
        fps_idle: float = 5.0,
        fps_active: float = 15.0,
        ocr_lang: str = "exocet_blizz",
        on_result: Callable[[PipelineResult], None] | None = None,
    ):
        self.capture = ScreenCapture(fps_idle=fps_idle, fps_active=fps_active)
        self.pipeline = RecognitionPipeline(
            conn=conn,
            economy=economy,
            ocr_lang=ocr_lang,
        )
        self._on_result = on_result

    def _frame_callback(self, frame: np.ndarray) -> None:
        """Called for each captured frame."""
        result = self.pipeline.process_frame(frame)

        if result:
            self.capture.set_active(True)
            if self._on_result:
                self._on_result(result)
        else:
            self.capture.set_active(False)

    def run(self) -> None:
        """Run the capture + recognition loop (blocking)."""
        self.capture.capture_loop(self._frame_callback)

    def stop(self) -> None:
        """Stop the recognition thread."""
        self.capture.stop()
