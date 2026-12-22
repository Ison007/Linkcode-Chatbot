"""Layout & table parser using IBM Docling (with lightweight PyMuPDF fallback for local PDFs)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class LayoutResult:
    engine: str
    markdown: str
    table_count: int
    metadata: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "engine": self.engine,
            "markdown": self.markdown,
            "table_count": self.table_count,
            "metadata": self.metadata,
        }


def parse_document_layout(path: Path, *, allow_pymupdf_fallback: bool = True) -> LayoutResult:
    try:
        from docling.document_converter import DocumentConverter

        converter = DocumentConverter()
        conv = converter.convert(str(path))
        doc = conv.document
        md = doc.export_to_markdown()
        tables = list(getattr(doc, "tables", []) or [])
        return LayoutResult(
            engine="docling",
            markdown=md,
            table_count=len(tables),
            metadata={"source": path.name},
        )
    except ImportError:
        if not allow_pymupdf_fallback or path.suffix.lower() != ".pdf":
            raise RuntimeError(
                "IBM Docling is not installed. Install vision_pipeline/requirements-vision.txt "
                "in the isolated vision venv to parse images/complex multi-column layouts."
            )

    # Lightweight local fallback for digital PDFs using PyMuPDF (fitz)
    import fitz

    parts: list[str] = []
    with fitz.open(str(path)) as pdf:
        for i, page in enumerate(pdf, start=1):
            parts.append(f"## Page {i}\n{page.get_text('text').strip()}")
        page_count = len(pdf)
    return LayoutResult(
        engine="pymupdf_fallback",
        markdown="\n\n".join(parts),
        table_count=0,
        metadata={"source": path.name, "pages": page_count},
    )
