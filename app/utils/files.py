from __future__ import annotations

import shutil
from pathlib import Path


class FileValidationError(ValueError):
    pass


def validate_pdf(filename: str | None, content_type: str | None) -> None:
    if not filename:
        raise FileValidationError("A filename is required.")
    if not filename.lower().endswith(".pdf"):
        raise FileValidationError("Only PDF files are accepted.")
    if content_type and content_type not in {"application/pdf", "application/octet-stream"}:
        raise FileValidationError("The uploaded file is not identified as a PDF.")


def safe_remove(path: Path) -> None:
    if path.is_dir():
        shutil.rmtree(path, ignore_errors=True)
    elif path.exists():
        path.unlink(missing_ok=True)
