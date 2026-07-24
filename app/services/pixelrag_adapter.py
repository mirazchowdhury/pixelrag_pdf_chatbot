from __future__ import annotations

import json
from pathlib import Path

from app.config import settings


class PixelRAGAdapter:
    """
    Integration boundary for visual indexing and retrieval.

    The testing implementation writes a small index manifest so the full API and
    user interface can be tested without a GPU model. Replace these methods with
    calls to the selected PixelRAG renderer, visual embedding model, and vector
    store when the model environment is ready.
    """

    def index_document(self, document_id: str, page_manifest: list[dict]) -> Path:
        index_manifest = {
            "document_id": document_id,
            "mode": settings.pixelrag_mode,
            "page_count": len(page_manifest),
            "pages": [
                {
                    "page_number": page["page_number"],
                    "image_path": page["image_path"],
                }
                for page in page_manifest
            ],
        }
        output_path = settings.index_dir / f"{document_id}_pixelrag.json"
        output_path.write_text(
            json.dumps(index_manifest, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return output_path

    def export_extracted_text(
        self, document_id: str, page_manifest: list[dict]
    ) -> Path:
        """Persist PixelRAG's page-level extracted text for downstream structuring."""
        output_dir = settings.extracted_dir / document_id
        output_dir.mkdir(parents=True, exist_ok=True)
        output_path = output_dir / "pixelrag_extracted.md"
        sections = []
        for page in page_manifest:
            text = page.get("text", "").strip()
            if text:
                sections.append(f"## Page {page['page_number']}\n\n{text}")
        if not sections:
            raise ValueError("PixelRAG produced no extractable text for this PDF.")
        output_path.write_text("\n\n".join(sections) + "\n", encoding="utf-8")
        return output_path

    def delete_document(self, document_id: str) -> None:
        for suffix in ("_pixelrag.json", "_pages.json"):
            path = settings.index_dir / f"{document_id}{suffix}"
            path.unlink(missing_ok=True)
