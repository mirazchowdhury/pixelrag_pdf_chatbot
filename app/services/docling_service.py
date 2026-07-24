from __future__ import annotations

import json
from pathlib import Path

from app.config import settings


class DoclingService:
    """Turn PixelRAG-extracted text into Docling Markdown and JSON artifacts."""

    def structure_extracted_text(
        self, document_id: str, extracted_text_path: Path
    ) -> dict[str, Path]:
        try:
            from docling.datamodel.base_models import InputFormat
            from docling.document_converter import DocumentConverter
        except ImportError as exc:
            raise RuntimeError(
                "Docling is not installed. Run: pip install -r requirements.txt"
            ) from exc

        extracted_text = extracted_text_path.read_text(encoding="utf-8").strip()
        if not extracted_text:
            raise ValueError("The PixelRAG extracted-text artifact is empty.")

        converter = DocumentConverter()
        result = converter.convert_string(
            extracted_text,
            format=InputFormat.MD,
            name=f"{document_id}_pixelrag_extracted",
        )
        structured_markdown = result.document.export_to_markdown()
        structured_json = result.document.export_to_dict()

        output_dir = settings.structured_dir / document_id
        output_dir.mkdir(parents=True, exist_ok=True)
        markdown_path = output_dir / "document.md"
        json_path = output_dir / "document.json"
        markdown_path.write_text(
            structured_markdown.rstrip() + "\n", encoding="utf-8"
        )
        json_path.write_text(
            json.dumps(structured_json, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return {"markdown": markdown_path, "json": json_path}
