"""File & magic-byte screener for Mode 2 Vision Ingestion.

Blocks spoofed extensions, oversized uploads, decompression bombs, and unsafe metadata
BEFORE any image preprocessing, OCR, or VLM code touches the file.
"""

from __future__ import annotations

import hashlib
import io
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, UnidentifiedImageError

MAX_FILE_BYTES = 15 * 1024 * 1024  # 15 MB
MAX_IMAGE_PIXELS = 40_000_000      # 40 MP decompression-bomb cap
MIN_IMAGE_DIM = 120                # reject tiny icons/tracking pixels

# Prevent Pillow decompression-bomb warnings from turning into DoS
Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS

ALLOWED_MIMES = {"image/png", "image/jpeg", "image/webp", "application/pdf"}


@dataclass(frozen=True)
class ScreeningResult:
    ok: bool
    reason: str
    mime_type: str | None
    sha256: str
    size_bytes: int
    width: int | None = None
    height: int | None = None
    cleaned_bytes: bytes | None = None


def detect_mime_from_magic(data: bytes) -> str | None:
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data.startswith(b"%PDF-"):
        return "application/pdf"
    return None


def screen_bytes(data: bytes, filename: str = "upload", *, strip_metadata: bool = True) -> ScreeningResult:
    size = len(data)
    digest = hashlib.sha256(data).hexdigest()

    if size == 0:
        return ScreeningResult(False, "Empty file.", None, digest, size)
    if size > MAX_FILE_BYTES:
        return ScreeningResult(False, f"File exceeds {MAX_FILE_BYTES // (1024 * 1024)} MB limit.", None, digest, size)

    mime = detect_mime_from_magic(data)
    if mime not in ALLOWED_MIMES:
        return ScreeningResult(False, f"Unsupported or spoofed file signature for {filename!r}.", mime, digest, size)

    if mime == "application/pdf":
        return ScreeningResult(True, "ok", mime, digest, size, cleaned_bytes=data)

    try:
        with Image.open(io.BytesIO(data)) as img:
            img.verify()
        with Image.open(io.BytesIO(data)) as img:
            w, h = img.size
            if w < MIN_IMAGE_DIM or h < MIN_IMAGE_DIM:
                return ScreeningResult(False, f"Image too small ({w}x{h}px; min {MIN_IMAGE_DIM}px).", mime, digest, size, w, h)
            if w * h > MAX_IMAGE_PIXELS:
                return ScreeningResult(False, f"Image pixel count exceeds {MAX_IMAGE_PIXELS}.", mime, digest, size, w, h)
            if strip_metadata:
                clean = Image.new("RGB" if img.mode not in ("RGB", "RGBA") else img.mode, img.size)
                clean.paste(img.convert(clean.mode))
                buf = io.BytesIO()
                fmt = {"image/png": "PNG", "image/jpeg": "JPEG", "image/webp": "WEBP"}[mime]
                clean.save(buf, format=fmt)
                cleaned = buf.getvalue()
            else:
                cleaned = data
            return ScreeningResult(True, "ok", mime, digest, size, w, h, cleaned_bytes=cleaned)
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError) as exc:
        return ScreeningResult(False, f"Corrupt or unsafe image: {exc}", mime, digest, size)


def screen_file(path: Path, allowed_root: Path | None = None, *, strip_metadata: bool = True) -> ScreeningResult:
    resolved = path.resolve()
    if allowed_root is not None:
        root_resolved = allowed_root.resolve()
        try:
            resolved.relative_to(root_resolved)
        except ValueError:
            return ScreeningResult(False, "Path escapes allowed directory.", None, "", 0)
    if not resolved.is_file():
        return ScreeningResult(False, f"File not found: {resolved.name}", None, "", 0)
    return screen_bytes(resolved.read_bytes(), filename=resolved.name, strip_metadata=strip_metadata)
