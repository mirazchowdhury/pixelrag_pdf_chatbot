from __future__ import annotations

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api.chat import router as chat_router
from app.api.documents import router as documents_router
from app.api.health import router as health_router
from app.config import ensure_directories, settings
from app.core.logging_config import configure_logging
from app.database import initialize_database


configure_logging()
ensure_directories()
initialize_database()

app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="Testing API for a dynamic PDF question answering chatbot.",
)

app.include_router(health_router)
app.include_router(documents_router)
app.include_router(chat_router)

app.mount("/static", StaticFiles(directory=settings.frontend_dir), name="static")


@app.get("/", include_in_schema=False)
def serve_frontend() -> FileResponse:
    return FileResponse(settings.frontend_dir / "index.html")


@app.get("/evidence/{document_id}/{filename}", include_in_schema=False)
def serve_evidence(document_id: str, filename: str) -> FileResponse:
    safe_name = filename.replace("/", "").replace("\\", "")
    image_path = settings.rendered_dir / document_id / safe_name
    if not image_path.exists():
        raise HTTPException(status_code=404, detail="Evidence image not found.")
    return FileResponse(image_path)


@app.get("/summaries/{document_id}/README.md", include_in_schema=False)
def serve_summary(document_id: str) -> FileResponse:
    summary_path = settings.summary_dir / document_id / "README.md"
    if not summary_path.exists():
        raise HTTPException(status_code=404, detail="Summary README not found.")
    return FileResponse(summary_path, media_type="text/markdown", filename="README.md")


@app.get("/structured/{document_id}/document.md", include_in_schema=False)
def serve_structured_markdown(document_id: str) -> FileResponse:
    path = settings.structured_dir / document_id / "document.md"
    if not path.exists():
        raise HTTPException(status_code=404, detail="Structured Markdown not found.")
    return FileResponse(path, media_type="text/markdown", filename="document.md")


@app.get("/structured/{document_id}/document.json", include_in_schema=False)
def serve_structured_json(document_id: str) -> FileResponse:
    path = settings.structured_dir / document_id / "document.json"
    if not path.exists():
        raise HTTPException(status_code=404, detail="Structured JSON not found.")
    return FileResponse(path, media_type="application/json", filename="document.json")


@app.get("/extracted/{document_id}/pixelrag_extracted.md", include_in_schema=False)
def serve_extracted_text(document_id: str) -> FileResponse:
    path = settings.extracted_dir / document_id / "pixelrag_extracted.md"
    if not path.exists():
        raise HTTPException(status_code=404, detail="Extracted text not found.")
    return FileResponse(path, media_type="text/markdown", filename="pixelrag_extracted.md")
