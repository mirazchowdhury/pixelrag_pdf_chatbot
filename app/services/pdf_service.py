from __future__ import annotations

import json
from pathlib import Path

import fitz

from app.config import settings


class PDFService:
    def render_and_extract(self, document_id: str, pdf_path: Path) -> dict:
        output_dir = settings.rendered_dir / document_id
        output_dir.mkdir(parents=True, exist_ok=True)

        document = fitz.open(pdf_path)
        page_manifest: list[dict] = []
        matrix = fitz.Matrix(settings.render_zoom, settings.render_zoom)

        for index, page in enumerate(document):
            page_number = index + 1
            image_path = output_dir / f"page_{page_number:04d}.png"
            pixmap = page.get_pixmap(matrix=matrix, alpha=False)
            pixmap.save(image_path)

            text = page.get_text("text").strip()
            page_manifest.append(
                {
                    "page_number": page_number,
                    "image_path": str(image_path),
                    "text": text,
                }
            )

        document.close()

        manifest_path = settings.index_dir / f"{document_id}_pages.json"
        manifest_path.write_text(
            json.dumps(page_manifest, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        return {
            "total_pages": len(page_manifest),
            "manifest_path": str(manifest_path),
            "pages": page_manifest,
        }
