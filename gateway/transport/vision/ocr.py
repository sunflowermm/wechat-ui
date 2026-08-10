"""OCR：rapidocr-onnxruntime（懒加载）。"""

from __future__ import annotations

import logging
from typing import Any, List, Optional, Tuple

logger = logging.getLogger(__name__)

# (text, confidence)
OcrLine = Tuple[str, float]


class OcrEngine:
    def __init__(self) -> None:
        self._engine: Any = None
        self._failed: Optional[str] = None

    def _ensure(self) -> Any:
        if self._engine is not None:
            return self._engine
        if self._failed:
            raise RuntimeError(self._failed)
        try:
            from rapidocr_onnxruntime import RapidOCR

            self._engine = RapidOCR()
            return self._engine
        except Exception as e:
            self._failed = f"OCR 不可用（请安装 rapidocr-onnxruntime）: {e}"
            raise RuntimeError(self._failed) from e

    def recognize(self, image_bgr_or_rgb) -> List[OcrLine]:
        """image: numpy ndarray 或 PIL Image。"""
        import numpy as np
        from PIL import Image

        eng = self._ensure()
        if isinstance(image_bgr_or_rgb, Image.Image):
            arr = np.array(image_bgr_or_rgb.convert("RGB"))
        else:
            arr = np.asarray(image_bgr_or_rgb)
        result, _ = eng(arr)
        lines: List[OcrLine] = []
        if not result:
            return lines
        for item in result:
            # item: [box, text, score]
            try:
                text = str(item[1]).strip()
                score = float(item[2]) if len(item) > 2 else 1.0
            except Exception:
                continue
            if text:
                lines.append((text, score))
        return lines
