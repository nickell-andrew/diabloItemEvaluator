"""OCR engine with Tesseract primary and PaddleOCR fallback."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from d2eval.config import BUNDLED_DATA_DIR

logger = logging.getLogger(__name__)


@dataclass
class OcrResult:
    """Result from OCR processing."""
    text: str
    confidence: float  # 0-100
    engine: str        # "tesseract" or "paddleocr"


class OcrEngine:
    """Two-tier OCR engine: Tesseract primary, PaddleOCR fallback.

    PaddleOCR is lazily loaded only when Tesseract confidence is low.
    """

    def __init__(
        self,
        tesseract_lang: str = "exocet_blizz",
        confidence_threshold: float = 70.0,
        enable_fallback: bool = True,
        tessdata_dir: str = "",
    ):
        self._tesseract_lang = tesseract_lang
        self._confidence_threshold = confidence_threshold
        self._enable_fallback = enable_fallback
        self._paddle_ocr = None  # Lazy loaded

        # Resolve tessdata directory: explicit > bundled > system default
        if tessdata_dir:
            self._tessdata_dir = tessdata_dir
        else:
            bundled = BUNDLED_DATA_DIR / "tessdata"
            traineddata = bundled / f"{tesseract_lang}.traineddata"
            self._tessdata_dir = str(bundled) if traineddata.is_file() else ""

    def recognize(self, image: np.ndarray) -> OcrResult:
        """Run OCR on a preprocessed image.

        Tries Tesseract first. If confidence is below threshold,
        falls back to PaddleOCR (if enabled and available).
        """
        # Tier 1: Tesseract
        result = self._tesseract_ocr(image)

        if result.confidence >= self._confidence_threshold:
            return result

        # Tier 2: PaddleOCR fallback
        if self._enable_fallback:
            paddle_result = self._paddle_ocr_recognize(image)
            if paddle_result and paddle_result.confidence > result.confidence:
                logger.debug(
                    "Using PaddleOCR result (%.1f%%) over Tesseract (%.1f%%)",
                    paddle_result.confidence, result.confidence,
                )
                return paddle_result

        return result

    @property
    def _tesseract_config(self) -> str:
        """Build Tesseract config string."""
        parts = ["--psm 6"]  # Assume uniform block of text
        if self._tessdata_dir:
            parts.append(f"--tessdata-dir {self._tessdata_dir}")
        return " ".join(parts)

    def _tesseract_ocr(self, image: np.ndarray) -> OcrResult:
        """Run Tesseract OCR."""
        try:
            import pytesseract

            # Use image_to_data for confidence info
            data = pytesseract.image_to_data(
                image,
                lang=self._tesseract_lang,
                config=self._tesseract_config,
                output_type=pytesseract.Output.DICT,
            )

            # Extract text and confidence, preserving line structure.
            # Tesseract's image_to_data provides block/par/line numbers
            # that let us reconstruct newlines between detected lines.
            lines: list[list[str]] = []
            confidences = []
            prev_line_key = None

            for i, word in enumerate(data["text"]):
                conf = int(data["conf"][i])
                if conf <= 0 or not word.strip():
                    continue

                line_key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
                if line_key != prev_line_key:
                    lines.append([])
                    prev_line_key = line_key

                lines[-1].append(word.strip())
                confidences.append(conf)

            text = "\n".join(" ".join(words) for words in lines)
            avg_conf = sum(confidences) / len(confidences) if confidences else 0

            return OcrResult(text=text, confidence=avg_conf, engine="tesseract")

        except Exception as e:
            logger.warning("Tesseract OCR failed: %s", e)
            # Fallback: try simple image_to_string
            try:
                import pytesseract
                text = pytesseract.image_to_string(
                    image,
                    lang=self._tesseract_lang,
                    config=self._tesseract_config,
                )
                return OcrResult(text=text.strip(), confidence=50.0, engine="tesseract")
            except Exception:
                return OcrResult(text="", confidence=0.0, engine="tesseract")

    def _paddle_ocr_recognize(self, image: np.ndarray) -> OcrResult | None:
        """Run PaddleOCR (lazily loaded)."""
        try:
            if self._paddle_ocr is None:
                logger.info("Loading PaddleOCR model (first use)...")
                from paddleocr import PaddleOCR
                self._paddle_ocr = PaddleOCR(use_angle_cls=True, lang="en", show_log=False)

            results = self._paddle_ocr.ocr(image, cls=True)
            if not results or not results[0]:
                return None

            lines = []
            confidences = []
            for line in results[0]:
                text = line[1][0]
                conf = line[1][1] * 100  # PaddleOCR returns 0-1
                lines.append(text)
                confidences.append(conf)

            full_text = "\n".join(lines)
            avg_conf = sum(confidences) / len(confidences) if confidences else 0

            return OcrResult(text=full_text, confidence=avg_conf, engine="paddleocr")

        except ImportError:
            logger.debug("PaddleOCR not installed, skipping fallback")
            return None
        except Exception as e:
            logger.warning("PaddleOCR failed: %s", e)
            return None
