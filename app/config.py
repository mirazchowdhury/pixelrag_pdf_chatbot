from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import os

from dotenv import load_dotenv


BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


@dataclass(frozen=True)
class Settings:
    app_name: str = os.getenv("APP_NAME", "PixelRAG PDF Chatbot")
    app_version: str = os.getenv("APP_VERSION", "0.1.0")
    host: str = os.getenv("HOST", "127.0.0.1")
    port: int = int(os.getenv("PORT", "8000"))
    debug: bool = os.getenv("DEBUG", "true").lower() == "true"
    max_upload_mb: int = int(os.getenv("MAX_UPLOAD_MB", "50"))
    render_zoom: float = float(os.getenv("RENDER_ZOOM", "1.6"))
    retrieval_top_k: int = int(os.getenv("RETRIEVAL_TOP_K", "3"))
    retrieval_min_score: float = float(os.getenv("RETRIEVAL_MIN_SCORE", "0.015"))
    embedding_model: str = os.getenv(
        "EMBEDDING_MODEL", "qwen3-embedding:0.6b"
    )
    embedding_batch_size: int = int(os.getenv("EMBEDDING_BATCH_SIZE", "64"))
    embedding_min_score: float = float(os.getenv("EMBEDDING_MIN_SCORE", "0.30"))
    chroma_collection: str = os.getenv(
        "CHROMA_COLLECTION", "pdf_chunks_qwen3_06b"
    )
    pixelrag_mode: str = os.getenv("PIXELRAG_MODE", "testing")
    llm_provider: str = os.getenv("LLM_PROVIDER", "ollama").lower()
    ollama_base_url: str = os.getenv(
        "OLLAMA_BASE_URL", "http://127.0.0.1:11434"
    ).rstrip("/")
    ollama_model: str = os.getenv("OLLAMA_MODEL", "qwen3:4b")
    ollama_timeout_seconds: int = int(os.getenv("OLLAMA_TIMEOUT_SECONDS", "120"))
    ollama_num_ctx: int = int(os.getenv("OLLAMA_NUM_CTX", "3072"))
    ollama_num_predict: int = int(os.getenv("OLLAMA_NUM_PREDICT", "1200"))
    ollama_keep_alive: str = os.getenv("OLLAMA_KEEP_ALIVE", "30m")
    ollama_blocked_models: str = os.getenv("OLLAMA_BLOCKED_MODELS", "qwen3:4b")
    whisper_model: str = os.getenv("WHISPER_MODEL", "turbo")
    whisper_device: str = os.getenv("WHISPER_DEVICE", "auto")
    whisper_compute_type: str = os.getenv("WHISPER_COMPUTE_TYPE", "auto")

    frontend_dir: Path = BASE_DIR / "frontend"
    storage_dir: Path = BASE_DIR / "storage"
    upload_dir: Path = storage_dir / "uploads"
    rendered_dir: Path = storage_dir / "rendered_pages"
    tile_dir: Path = storage_dir / "tiles"
    index_dir: Path = storage_dir / "indexes"
    database_dir: Path = storage_dir / "database"
    summary_dir: Path = storage_dir / "summaries"
    extracted_dir: Path = storage_dir / "extracted"
    structured_dir: Path = storage_dir / "structured"
    chroma_dir: Path = storage_dir / "chroma"
    audio_temp_dir: Path = storage_dir / "audio_temp"
    database_path: Path = database_dir / "app.db"


settings = Settings()


def ensure_directories() -> None:
    for path in (
        settings.upload_dir,
        settings.rendered_dir,
        settings.tile_dir,
        settings.index_dir,
        settings.database_dir,
        settings.summary_dir,
        settings.extracted_dir,
        settings.structured_dir,
        settings.chroma_dir,
        settings.audio_temp_dir,
    ):
        path.mkdir(parents=True, exist_ok=True)
