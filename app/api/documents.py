import json
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, File, HTTPException, UploadFile, status

from app.models.schemas import (
    DeleteResponse,
    DocumentListResponse,
    DocumentResponse,
    UploadResponse,
    SummaryResponse,
)
from app.config import settings
from app.repositories.document_repository import DocumentRepository
from app.services.document_service import DocumentService
from app.services.pdf_service import PDFService
from app.services.pixelrag_adapter import PixelRAGAdapter
from app.services.ollama_service import OllamaError, OllamaService
from app.services.summary_service import SummaryService
from app.services.docling_service import DoclingService
from app.services.vector_service import ChromaVectorService
from app.utils.files import FileValidationError


router = APIRouter(prefix="/api/documents", tags=["documents"])
repository = DocumentRepository()
document_service = DocumentService(
    repository,
    PDFService(),
    PixelRAGAdapter(),
    DoclingService(),
    ChromaVectorService(),
)
summary_service = SummaryService(OllamaService())


def serialize_document(document) -> DocumentResponse:
    return DocumentResponse(
        document_id=document.id,
        filename=document.filename,
        status=document.status,
        progress=document.progress,
        total_pages=document.total_pages,
        embedding_chunks=document_service.vector_service.count_document_chunks(
            document.id
        ),
        embedding_model=settings.embedding_model,
        error_message=document.error_message,
        created_at=document.created_at,
    )


@router.post("/upload", response_model=UploadResponse, status_code=status.HTTP_202_ACCEPTED)
async def upload_document(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
) -> UploadResponse:
    try:
        document = await document_service.save_upload(file)
    except (FileValidationError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    background_tasks.add_task(document_service.process_document, document.id)
    return UploadResponse(
        document_id=document.id,
        filename=document.filename,
        status="processing",
    )


@router.get("", response_model=DocumentListResponse)
def list_documents() -> DocumentListResponse:
    return DocumentListResponse(
        documents=[serialize_document(item) for item in repository.list_all()]
    )


@router.get("/{document_id}", response_model=DocumentResponse)
def get_document(document_id: str) -> DocumentResponse:
    document = repository.get(document_id)
    if not document:
        raise HTTPException(status_code=404, detail="Document not found.")
    return serialize_document(document)


@router.get("/{document_id}/status", response_model=DocumentResponse)
def get_document_status(document_id: str) -> DocumentResponse:
    return get_document(document_id)


@router.post("/{document_id}/summary-readme", response_model=SummaryResponse)
def generate_summary_readme(document_id: str, model: Optional[str] = None) -> SummaryResponse:
    document = repository.get(document_id)
    if not document:
        raise HTTPException(status_code=404, detail="Document not found.")
    if document.status != "ready":
        raise HTTPException(status_code=409, detail="Document processing is not complete.")
    try:
        summary_service.create_readme(document, model)
    except (OllamaError, ValueError, OSError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return SummaryResponse(
        document_id=document.id,
        filename=document.filename,
        readme_url=f"/summaries/{document.id}/README.md",
    )


@router.delete("/{document_id}", response_model=DeleteResponse)
def delete_document(document_id: str) -> DeleteResponse:
    deleted = document_service.delete_document(document_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Document not found.")
    return DeleteResponse(document_id=document_id, deleted=True)
