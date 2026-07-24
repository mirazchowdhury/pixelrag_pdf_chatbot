from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: str
    app_name: str
    version: str


class DocumentResponse(BaseModel):
    document_id: str
    filename: str
    status: str
    progress: int
    total_pages: int
    embedding_chunks: int = 0
    embedding_model: Optional[str] = None
    error_message: Optional[str] = None
    created_at: str


class DocumentListResponse(BaseModel):
    documents: list[DocumentResponse]


class UploadResponse(BaseModel):
    document_id: str
    filename: str
    status: str


class DeleteResponse(BaseModel):
    document_id: str
    deleted: bool


class SummaryResponse(BaseModel):
    document_id: str
    filename: str
    readme_url: str


class ChatQueryRequest(BaseModel):
    document_ids: list[str] = Field(default_factory=list)
    question: str = Field(min_length=2, max_length=3000)
    session_id: Optional[str] = None
    model: Optional[str] = None
    language: Literal["auto", "bn", "en", "banglish"] = "auto"


class OllamaModelsResponse(BaseModel):
    models: list[str]
    default_model: str


class VoiceTranscriptionResponse(BaseModel):
    text: str
    detected_language: str
    model: str


class SourceResponse(BaseModel):
    document_id: str
    filename: str
    page_number: int
    evidence_url: str
    score: float
    excerpt: Optional[str] = None


class ChatQueryResponse(BaseModel):
    answer: str
    session_id: str
    confidence: Literal["low", "medium", "high"]
    sources: list[SourceResponse]


class ChatMessageResponse(BaseModel):
    role: str
    content: str
    sources: list[SourceResponse]
    created_at: str


class ChatHistoryResponse(BaseModel):
    session_id: str
    messages: list[ChatMessageResponse]
