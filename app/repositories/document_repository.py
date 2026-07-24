from __future__ import annotations

from datetime import datetime, timezone

from app.database import get_connection
from app.models.entities import DocumentEntity


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class DocumentRepository:
    def create(self, document: DocumentEntity) -> None:
        with get_connection() as connection:
            connection.execute(
                """
                INSERT INTO documents (
                    id, filename, stored_filename, file_path, status, progress,
                    total_pages, error_message, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    document.id,
                    document.filename,
                    document.stored_filename,
                    document.file_path,
                    document.status,
                    document.progress,
                    document.total_pages,
                    document.error_message,
                    document.created_at,
                    document.updated_at,
                ),
            )

    def list_all(self) -> list[DocumentEntity]:
        with get_connection() as connection:
            rows = connection.execute(
                "SELECT * FROM documents ORDER BY created_at DESC"
            ).fetchall()
        return [DocumentEntity.from_row(row) for row in rows]

    def get(self, document_id: str) -> DocumentEntity | None:
        with get_connection() as connection:
            row = connection.execute(
                "SELECT * FROM documents WHERE id = ?", (document_id,)
            ).fetchone()
        return DocumentEntity.from_row(row) if row else None

    def update_status(
        self,
        document_id: str,
        status: str,
        progress: int,
        total_pages: int | None = None,
        error_message: str | None = None,
    ) -> None:
        fields = ["status = ?", "progress = ?", "updated_at = ?", "error_message = ?"]
        values: list[object] = [status, progress, utc_now(), error_message]
        if total_pages is not None:
            fields.append("total_pages = ?")
            values.append(total_pages)
        values.append(document_id)

        with get_connection() as connection:
            connection.execute(
                f"UPDATE documents SET {', '.join(fields)} WHERE id = ?",
                values,
            )

    def delete(self, document_id: str) -> bool:
        with get_connection() as connection:
            cursor = connection.execute(
                "DELETE FROM documents WHERE id = ?", (document_id,)
            )
        return cursor.rowcount > 0
