import json
import uuid
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from starlette.concurrency import run_in_threadpool

from app.config import settings
from app.models.schemas import (
    ChatHistoryResponse,
    ChatQueryRequest,
    ChatQueryResponse,
    OllamaModelsResponse,
    VoiceTranscriptionResponse,
)
from app.repositories.chat_repository import ChatRepository
from app.repositories.document_repository import DocumentRepository
from app.services.chat_service import ChatService
from app.services.ollama_service import OllamaService
from app.services.ollama_service import OllamaError
from app.services.retrieval_service import RetrievalService
from app.services.vector_service import ChromaVectorService, VectorStoreError
from app.services.speech_service import SpeechRecognitionError, SpeechService


router = APIRouter(prefix="/api/chat", tags=["chat"])
document_repository = DocumentRepository()
chat_repository = ChatRepository()
chat_service = ChatService(
    RetrievalService(document_repository),
    chat_repository,
    OllamaService(),
)
ollama_service = OllamaService()
speech_service = SpeechService()
vector_service = ChromaVectorService()


@router.get("/models", response_model=OllamaModelsResponse)
def list_ollama_models() -> OllamaModelsResponse:
    try:
        models = ollama_service.list_models()
    except OllamaError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return OllamaModelsResponse(models=models, default_model=settings.ollama_model)


@router.post("/models/warmup")
def warmup_ollama_model(model: Optional[str] = None) -> dict:
    try:
        ollama_service.warmup(model)
    except OllamaError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    embedding_ready = False
    embedding_dimensions = None
    try:
        embedding_dimensions = vector_service.warmup_embedding()
        embedding_ready = True
    except VectorStoreError:
        pass
    return {
        "model": model or settings.ollama_model,
        "ready": True,
        "embedding_model": settings.embedding_model,
        "embedding_ready": embedding_ready,
        "embedding_dimensions": embedding_dimensions,
    }


@router.post("/transcribe", response_model=VoiceTranscriptionResponse)
async def transcribe_voice(
    file: UploadFile = File(...),
    language: str = "auto",
    model: Optional[str] = None,
) -> VoiceTranscriptionResponse:
    suffix = Path(file.filename or "voice.webm").suffix or ".webm"
    audio_path = settings.audio_temp_dir / f"{uuid.uuid4()}{suffix}"
    try:
        content = await file.read()
        if not content:
            raise HTTPException(status_code=400, detail="The voice recording is empty.")
        audio_path.write_bytes(content)
        result = await run_in_threadpool(
            speech_service.transcribe, audio_path, language
        )
        text = result["text"]
        if language == "banglish":
            try:
                text = await run_in_threadpool(
                    ollama_service.transliterate_banglish, text, model
                )
            except OllamaError:
                pass
        return VoiceTranscriptionResponse(
            text=text,
            detected_language=result["detected_language"],
            model=settings.whisper_model,
        )
    except SpeechRecognitionError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    finally:
        audio_path.unlink(missing_ok=True)


@router.post("/query", response_model=ChatQueryResponse)
def query_documents(request: ChatQueryRequest) -> ChatQueryResponse:
    missing = [
        document_id
        for document_id in request.document_ids
        if document_repository.get(document_id) is None
    ]
    if missing:
        raise HTTPException(
            status_code=404,
            detail=f"Unknown document identifiers: {', '.join(missing)}",
        )

    result = chat_service.query(
        request.document_ids,
        request.question,
        request.session_id,
        request.model,
        request.language,
    )
    return ChatQueryResponse(**result)


@router.post("/query/stream")
def stream_query_documents(request: ChatQueryRequest) -> StreamingResponse:
    missing = [
        document_id
        for document_id in request.document_ids
        if document_repository.get(document_id) is None
    ]
    if missing:
        raise HTTPException(
            status_code=404,
            detail=f"Unknown document identifiers: {', '.join(missing)}",
        )

    def event_stream():
        for event in chat_service.stream_query(
            request.document_ids,
            request.question,
            request.session_id,
            request.model,
            request.language,
        ):
            yield json.dumps(event, ensure_ascii=False) + "\n"

    return StreamingResponse(event_stream(), media_type="application/x-ndjson")


@router.get("/sessions/{session_id}", response_model=ChatHistoryResponse)
def get_history(session_id: str) -> ChatHistoryResponse:
    messages = chat_repository.get_messages(session_id)
    return ChatHistoryResponse(session_id=session_id, messages=messages)


@router.delete("/sessions/{session_id}")
def clear_history(session_id: str) -> dict:
    deleted = chat_repository.delete_session(session_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Chat session not found.")
    return {"session_id": session_id, "deleted": True}
