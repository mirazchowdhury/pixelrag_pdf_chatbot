from __future__ import annotations

import json
import re
from pathlib import Path

from app.config import settings
from app.models.entities import DocumentEntity
from app.services.ollama_service import OllamaService


class SummaryService:
    def __init__(self, ollama_service: OllamaService) -> None:
        self.ollama_service = ollama_service

    def create_readme(self, document: DocumentEntity, model: str | None = None) -> Path:
        structured_path = settings.structured_dir / document.id / "document.md"
        if structured_path.exists():
            structured_text = structured_path.read_text(encoding="utf-8").strip()
            if not structured_text:
                raise ValueError("The Docling structured document is empty.")
            chunks = []
            for start in range(0, len(structured_text), 9000):
                chunk_text = structured_text[start:start + 9000]
                page_numbers = [
                    int(value)
                    for value in re.findall(r"(?im)^#{1,6}\s+Page\s+(\d+)", chunk_text)
                ]
                if page_numbers:
                    page_range = (
                        str(page_numbers[0])
                        if page_numbers[0] == page_numbers[-1]
                        else f"{page_numbers[0]}-{page_numbers[-1]}"
                    )
                else:
                    page_range = "structured document"
                chunks.append((page_range, chunk_text))

            section_summaries = [
                self.ollama_service.summarize_chunk(text, page_range, model)
                for page_range, text in chunks
            ]
            markdown = self.ollama_service.create_readme(
                document.filename, section_summaries, model
            )
            output_dir = settings.summary_dir / document.id
            output_dir.mkdir(parents=True, exist_ok=True)
            output_path = output_dir / "README.md"
            output_path.write_text(markdown.rstrip() + "\n", encoding="utf-8")
            return output_path

        manifest_path = settings.index_dir / f"{document.id}_pages.json"
        pages = json.loads(manifest_path.read_text(encoding="utf-8"))
        text_pages = [page for page in pages if page.get("text", "").strip()]
        if not text_pages:
            raise ValueError("This PDF contains no extractable text to summarize.")

        chunks = []
        current = []
        current_length = 0
        for page in text_pages:
            entry = f"[Page {page['page_number']}]\n{page['text'].strip()}"
            if current and current_length + len(entry) > 10000:
                chunks.append(current)
                current = []
                current_length = 0
            current.append((page["page_number"], entry))
            current_length += len(entry)
        if current:
            chunks.append(current)

        section_summaries = []
        for chunk in chunks:
            start_page = chunk[0][0]
            end_page = chunk[-1][0]
            page_range = str(start_page) if start_page == end_page else f"{start_page}-{end_page}"
            section_summaries.append(
                self.ollama_service.summarize_chunk(
                    "\n\n".join(item[1] for item in chunk), page_range, model
                )
            )

        markdown = self.ollama_service.create_readme(
            document.filename, section_summaries, model
        )
        output_dir = settings.summary_dir / document.id
        output_dir.mkdir(parents=True, exist_ok=True)
        output_path = output_dir / "README.md"
        output_path.write_text(markdown.rstrip() + "\n", encoding="utf-8")
        return output_path
