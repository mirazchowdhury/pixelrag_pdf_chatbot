from __future__ import annotations

import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import UploadFile

from app.config import settings
from app.models.entities import DocumentEntity
from app.repositories.document_repository import DocumentRepository
from app.services.pdf_service import PDFService
from app.services.pixelrag_adapter import PixelRAGAdapter
from app.services.docling_service import DoclingService
from app.services.vector_service import ChromaVectorService
from app.utils.files import safe_remove, validate_pdf


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class DocumentService:
    def __init__(
        self,
        repository: DocumentRepository,
        pdf_service: PDFService,
        pixelrag_adapter: PixelRAGAdapter,
        docling_service: DoclingService,
        vector_service: ChromaVectorService,
    ) -> None:
        self.repository = repository
        self.pdf_service = pdf_service
        self.pixelrag_adapter = pixelrag_adapter
        self.docling_service = docling_service
        self.vector_service = vector_service

    async def save_upload(self, upload: UploadFile) -> DocumentEntity:
        validate_pdf(upload.filename, upload.content_type)

        document_id = str(uuid.uuid4())
        original_name = Path(upload.filename or "document.pdf").name
        stored_filename = f"{document_id}.pdf"
        document_dir = settings.upload_dir / document_id
        document_dir.mkdir(parents=True, exist_ok=True)
        file_path = document_dir / stored_filename

        written = 0
        size_limit = settings.max_upload_mb * 1024 * 1024
        with file_path.open("wb") as output:
            while chunk := await upload.read(1024 * 1024):
                written += len(chunk)
                if written > size_limit:
                    output.close()
                    safe_remove(document_dir)
                    raise ValueError(
                        f"File exceeds the {settings.max_upload_mb} MB upload limit."
                    )
                output.write(chunk)

        now = utc_now()
        document = DocumentEntity(
            id=document_id,
            filename=original_name,
            stored_filename=stored_filename,
            file_path=str(file_path),
            status="uploaded",
            progress=5,
            total_pages=0,
            error_message=None,
            created_at=now,
            updated_at=now,
        )
        self.repository.create(document)
        return document

    def process_document(self, document_id: str) -> None:
        document = self.repository.get(document_id)
        if not document:
            return

        try:
            self.repository.update_status(document_id, "rendering", 20)
            result = self.pdf_service.render_and_extract(
                document_id,
                Path(document.file_path),
            )
            self.repository.update_status(
                document_id,
                "structuring",
                65,
                total_pages=result["total_pages"],
            )
            extracted_path = self.pixelrag_adapter.export_extracted_text(
                document_id, result["pages"]
            )
            structured = self.docling_service.structure_extracted_text(
                document_id, extracted_path
            )
            self.repository.update_status(
                document_id,
                "indexing",
                85,
                total_pages=result["total_pages"],
            )
            self.pixelrag_adapter.index_document(document_id, result["pages"])
            self.repository.update_status(
                document_id,
                "embedding",
                90,
                total_pages=result["total_pages"],
            )
            self.vector_service.index_document(
                document_id,
                document.filename,
                structured["markdown"],
                result["pages"],
            )
            self.repository.update_status(
                document_id,
                "ready",
                100,
                total_pages=result["total_pages"],
            )
        except Exception as exc:
            self.repository.update_status(
                document_id,
                "failed",
                100,
                error_message=str(exc),
            )

    def delete_document(self, document_id: str) -> bool:
        document = self.repository.get(document_id)
        if not document:
            return False

        safe_remove(settings.upload_dir / document_id)
        safe_remove(settings.rendered_dir / document_id)
        safe_remove(settings.tile_dir / document_id)
        safe_remove(settings.summary_dir / document_id)
        safe_remove(settings.extracted_dir / document_id)
        safe_remove(settings.structured_dir / document_id)
        self.pixelrag_adapter.delete_document(document_id)
        self.vector_service.delete_document(document_id)
        return self.repository.delete(document_id)
