"""PaddleOCR wrapper returning deterministic text lines, polygons, and confidence scores.

Uses lazy import so heavy PaddlePaddle weights are NEVER downloaded until Mode 2 extraction runs.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class OCRLine:
    text: str
    confidence: float
    bbox: list[list[float]]


@dataclass(frozen=True)
class OCRResult:
    engine: str
    lines: list[OCRLine]
    full_text: str
    mean_confidence: float
    low_confidence_lines: list[OCRLine]

    def to_dict(self) -> dict[str, Any]:
        return {
            "engine": self.engine,
            "lines": [asdict(ln) for ln in self.lines],
            "full_text": self.full_text,
            "mean_confidence": round(self.mean_confidence, 4),
            "low_confidence_count": len(self.low_confidence_lines),
        }


def run_paddle_ocr(
    image_path: Path,
    *,
    lang: str = "en",
    low_conf_threshold: float = 0.85,
) -> OCRResult:
    try:
        from paddleocr import PaddleOCR
    except ImportError as exc:
        raise RuntimeError(
            "PaddleOCR is not installed in this environment. Install vision_pipeline/requirements-vision.txt "
            "inside the isolated vision venv (or run inside Kaggle)."
        ) from exc

    ocr = PaddleOCR(use_angle_cls=True, lang=lang, show_log=False)
    raw = ocr.ocr(str(image_path), cls=True) or []
    lines: list[OCRLine] = []
    for page in raw:
        for entry in page or []:
            bbox, (txt, conf) = entry
            lines.append(OCRLine(text=str(txt).strip(), confidence=float(conf), bbox=bbox))

    mean_conf = sum(ln.confidence for ln in lines) / len(lines) if lines else 0.0
    low_lines = [ln for ln in lines if ln.confidence < low_conf_threshold]
    return OCRResult(
        engine="paddleocr",
        lines=lines,
        full_text="\n".join(ln.text for ln in lines if ln.text),
        mean_confidence=mean_conf,
        low_confidence_lines=low_lines,
    )
