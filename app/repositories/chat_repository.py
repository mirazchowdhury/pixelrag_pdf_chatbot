from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone

from app.database import get_connection


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class ChatRepository:
    def ensure_session(self, session_id: str | None, title: str) -> str:
        if session_id:
            with get_connection() as connection:
                exists = connection.execute(
                    "SELECT 1 FROM chat_sessions WHERE id = ?", (session_id,)
                ).fetchone()
            if exists:
                return session_id

        new_session_id = str(uuid.uuid4())
        with get_connection() as connection:
            connection.execute(
                "INSERT INTO chat_sessions (id, title, created_at) VALUES (?, ?, ?)",
                (new_session_id, title[:120], utc_now()),
            )
        return new_session_id

    def add_message(
        self,
        session_id: str,
        role: str,
        content: str,
        sources: list[dict] | None = None,
    ) -> None:
        with get_connection() as connection:
            connection.execute(
                """
                INSERT INTO chat_messages (
                    id, session_id, role, content, sources_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    str(uuid.uuid4()),
                    session_id,
                    role,
                    content,
                    json.dumps(sources or [], ensure_ascii=False),
                    utc_now(),
                ),
            )

    def get_messages(self, session_id: str) -> list[dict]:
        with get_connection() as connection:
            rows = connection.execute(
                """
                SELECT role, content, sources_json, created_at
                FROM chat_messages
                WHERE session_id = ?
                ORDER BY created_at ASC
                """,
                (session_id,),
            ).fetchall()

        return [
            {
                "role": row["role"],
                "content": row["content"],
                "sources": json.loads(row["sources_json"]),
                "created_at": row["created_at"],
            }
            for row in rows
        ]

    def delete_session(self, session_id: str) -> bool:
        with get_connection() as connection:
            cursor = connection.execute(
                "DELETE FROM chat_sessions WHERE id = ?", (session_id,)
            )
        return cursor.rowcount > 0
