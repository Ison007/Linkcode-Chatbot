"""OpenCV preprocessing pipeline for blurry/skewed WhatsApp & Canva flyers (Mode 2).

Steps: EXIF orientation fix -> upscale tiny posters -> CLAHE contrast boost ->
gentle denoising -> Hough/minAreaRect deskew -> optional PNG bytes export.
"""

from __future__ import annotations

import io
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps


@dataclass
class PreprocessResult:
    image_bgr: np.ndarray
    png_bytes: bytes
    original_size: tuple[int, int]
    processed_size: tuple[int, int]
    skew_angle_deg: float


def _load_exif_corrected(data: bytes) -> np.ndarray:
    with Image.open(io.BytesIO(data)) as im:
        im = ImageOps.exif_transpose(im).convert("RGB")
        arr = np.array(im)
    return cv2.cvtColor(arr, cv2.COLOR_RGB2BGR)


def _estimate_skew_angle(gray: np.ndarray) -> float:
    edges = cv2.Canny(gray, 50, 150, apertureSize=3)
    coords = np.column_stack(np.where(edges > 0))
    if len(coords) < 200:
        return 0.0
    rect = cv2.minAreaRect(coords.astype(np.float32))
    angle = rect[-1]
    if angle < -45:
        angle = 90 + angle
    elif angle > 45:
        angle = angle - 90
    # Clamp: don't blindly rotate upright posters with diagonal artwork
    if abs(angle) < 0.5 or abs(angle) > 12.0:
        return 0.0
    return float(angle)


def _rotate_bound(img: np.ndarray, angle_deg: float) -> np.ndarray:
    h, w = img.shape[:2]
    center = (w / 2.0, h / 2.0)
    mat = cv2.getRotationMatrix2D(center, angle_deg, 1.0)
    return cv2.warpAffine(img, mat, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)


def preprocess_image_bytes(
    data: bytes,
    *,
    min_width: int = 1280,
    max_width: int = 2400,
    apply_clahe: bool = True,
    apply_denoise: bool = True,
    apply_deskew: bool = True,
) -> PreprocessResult:
    img = _load_exif_corrected(data)
    orig_h, orig_w = img.shape[:2]

    # Adaptive resize so tiny brochure disclaimers stay crisp without blowing up RAM
    scale = 1.0
    if orig_w < min_width:
        scale = min(2.0, min_width / max(1, orig_w))
    elif orig_w > max_width:
        scale = max_width / orig_w
    if abs(scale - 1.0) > 1e-3:
        interp = cv2.INTER_CUBIC if scale > 1.0 else cv2.INTER_AREA
        img = cv2.resize(img, (int(orig_w * scale), int(orig_h * scale)), interpolation=interp)

    # Local contrast boost on L channel only (preserves color distinction for red badges/strikethroughs!)
    if apply_clahe:
        lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB)
        l_ch, a_ch, b_ch = cv2.split(lab)
        clahe = cv2.createCLAHE(clipLimit=1.8, tileGridSize=(8, 8))
        l_ch = clahe.apply(l_ch)
        img = cv2.cvtColor(cv2.merge((l_ch, a_ch, b_ch)), cv2.COLOR_LAB2BGR)

    if apply_denoise:
        img = cv2.fastNlMeansDenoisingColored(img, None, 3, 3, 7, 21)

    skew = 0.0
    if apply_deskew:
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        skew = _estimate_skew_angle(gray)
        if abs(skew) >= 0.5:
            img = _rotate_bound(img, skew)

    ok, encoded = cv2.imencode(".png", img)
    if not ok:
        raise RuntimeError("Failed to encode preprocessed PNG.")

    proc_h, proc_w = img.shape[:2]
    return PreprocessResult(
        image_bgr=img,
        png_bytes=encoded.tobytes(),
        original_size=(orig_w, orig_h),
        processed_size=(proc_w, proc_h),
        skew_angle_deg=round(skew, 3),
    )


def preprocess_image_file(path: Path, output_path: Path | None = None, **kwargs) -> PreprocessResult:
    res = preprocess_image_bytes(path.read_bytes(), **kwargs)
    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(res.png_bytes)
    return res
