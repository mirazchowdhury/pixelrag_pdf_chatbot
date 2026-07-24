from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass
class DocumentEntity:
    id: str
    filename: str
    stored_filename: str
    file_path: str
    status: str
    progress: int
    total_pages: int
    error_message: str | None
    created_at: str
    updated_at: str

    @classmethod
    def from_row(cls, row: Any) -> "DocumentEntity":
        return cls(**dict(row))
