from __future__ import annotations

from pathlib import Path
import json
import re

from app.repositories.chat_repository import ChatRepository
from app.config import settings
from app.services.ollama_service import OllamaError, OllamaService
from app.services.retrieval_service import RetrievalService


def needs_multilingual_expansion(question: str, language: str) -> bool:
    if language in {"bn", "banglish"}:
        return True
    return any("\u0980" <= character <= "\u09ff" for character in question)


def unknown_answer(language: str) -> str:
    if language == "bn":
        return "দুঃখিত, নির্বাচিত PDF-এ এই প্রশ্নের উত্তর পাওয়া যায়নি।"
    if language == "banglish":
        return "Dukkhito, selected PDF-e ei proshner answer paoa jayni."
    return "Sorry, the answer to this question was not found in the selected PDF."


SUMMARY_PATTERN = re.compile(
    r"\b(summary|summarize|summarise|overview|key points|whole pdf|entire pdf)\b|"
    r"সারাংশ|সংক্ষেপ|সামারি",
    re.IGNORECASE,
)


def is_summary_request(question: str) -> bool:
    return bool(SUMMARY_PATTERN.search(question))


SMALL_TALK_PATTERN = re.compile(
    r"^\s*(?:hi+|hello+|hey+|howdy|good\s+(?:morning|afternoon|evening)|"
    r"how\s+are\s+you|what(?:'s|\s+is)\s+up|thanks?(?:\s+you)?|thank\s+you|"
    r"i(?:'m|\s+am)\s+(?:fine|good|okay|ok|well)|(?:fine|good|okay|ok)|"
    r"bye|goodbye|see\s+you|who\s+are\s+you|what\s+can\s+you\s+do|"
    r"হাই|হ্যালো|হেলো|সালাম|আসসালামু\s+আলাইকুম|কেমন\s+আছ(?:ো|েন)|"
    r"ধন্যবাদ|বিদায়|আল্লাহ\s+হাফেজ|তুমি\s+কে|আপনি\s+কে|"
    r"kemon\s+acho|kemon\s+achen|ki\s+obostha|ami\s+(?:valo|bhalo|fine|good)\s+achi|"
    r"dhonnobad|salam|assalamu\s+alaikum|"
    r"(?:ami\s+)?(?:ekta\s+)?pdf\s+select\s+korechi(?:\s+tumi\s+dekhecho)?|"
    r"(?:can\s+you\s+see|did\s+you\s+see)\s+(?:the\s+)?(?:selected\s+)?pdf)"
    r"[\s!?.।]*$",
    re.IGNORECASE,
)


def is_small_talk(question: str) -> bool:
    return bool(SMALL_TALK_PATTERN.match(question))


class ChatService:
    def __init__(
        self,
        retrieval_service: RetrievalService,
        chat_repository: ChatRepository,
        ollama_service: OllamaService,
    ) -> None:
        self.retrieval_service = retrieval_service
        self.chat_repository = chat_repository
        self.ollama_service = ollama_service

    def _document_overview_matches(self, document_ids: list[str]) -> list[dict]:
        overview_matches = []
        for document_id in document_ids:
            document = self.retrieval_service.document_repository.get(document_id)
            if not document or document.status != "ready":
                continue
            manifest_path = settings.index_dir / f"{document_id}_pages.json"
            if not manifest_path.exists():
                continue
            pages = json.loads(manifest_path.read_text(encoding="utf-8"))
            selected_pages = []
            seen_page_numbers = set()
            for page in pages[:5]:
                if page.get("text", "").strip():
                    selected_pages.append(page)
                    seen_page_numbers.add(page["page_number"])

            major_heading_pattern = re.compile(
                r"^\s*\d+\.\s+.*(?:module|overview|introduction|navigation|tips|"
                r"troubleshooting|screenshots)",
                re.IGNORECASE,
            )
            for page in pages:
                first_lines = "\n".join(page.get("text", "").splitlines()[:3])
                if (
                    page["page_number"] not in seen_page_numbers
                    and major_heading_pattern.search(first_lines)
                ):
                    selected_pages.append(page)
                    seen_page_numbers.add(page["page_number"])

            context_parts = []
            for page in selected_pages[:28]:
                cleaned_text = " ".join(page.get("text", "").split())
                if cleaned_text:
                    context_parts.append(
                        f"[Page {page['page_number']}] {cleaned_text[:700]}"
                    )

            combined_context = "\n\n".join(context_parts)[:10000]
            for chunk_index in range(0, len(combined_context), 2400):
                chunk = combined_context[chunk_index:chunk_index + 2400]
                if not chunk.strip():
                    continue
                evidence_page = selected_pages[
                    min(chunk_index // 2400, len(selected_pages) - 1)
                ]
                overview_matches.append(
                    {
                        "document_id": document.id,
                        "filename": document.filename,
                        "page_number": evidence_page["page_number"],
                        "image_path": evidence_page["image_path"],
                        "score": 1.0,
                        "text": chunk,
                        "overview_context": True,
                    }
                )
        return overview_matches

    def query(
        self,
        document_ids: list[str],
        question: str,
        session_id: str | None,
        model: str | None = None,
        language: str = "auto",
    ) -> dict:
        session_id = self.chat_repository.ensure_session(session_id, question)
        self.chat_repository.add_message(session_id, "user", question)

        if not document_ids or is_small_talk(question):
            try:
                answer = self.ollama_service.generate_conversation(
                    self.chat_repository.get_messages(session_id), model, language
                )
                confidence = "high"
            except OllamaError:
                answer = "The local Ollama model is currently unavailable."
                confidence = "low"
            self.chat_repository.add_message(session_id, "assistant", answer, [])
            return {
                "answer": answer,
                "session_id": session_id,
                "confidence": confidence,
                "sources": [],
            }

        retrieval_query = question
        if settings.llm_provider == "ollama" and needs_multilingual_expansion(
            question, language
        ):
            try:
                retrieval_query = self.ollama_service.expand_search_query(question, model)
            except OllamaError:
                pass
        matches = (
            self._document_overview_matches(document_ids)
            if is_summary_request(question)
            else self.retrieval_service.search(document_ids, retrieval_query)
        )
        sources: list[dict] = []

        for item in matches:
            image_name = Path(item["image_path"]).name
            excerpt = " ".join(item["text"].split())[:500]
            sources.append(
                {
                    "document_id": item["document_id"],
                    "filename": item["filename"],
                    "page_number": item["page_number"],
                    "evidence_url": (
                        f"/evidence/{item['document_id']}/{image_name}"
                    ),
                    "score": item["score"],
                    "excerpt": excerpt or None,
                }
            )

        if not sources:
            answer = unknown_answer(language)
            confidence = "low"
        else:
            best = sources[0]
            excerpt = best.get("excerpt") or "Visual evidence is available in the cited page image."
            if settings.llm_provider == "ollama":
                try:
                    answer = self.ollama_service.generate_answer(
                        question, matches, model, language
                    )
                    confidence = "high" if best["score"] >= 0.12 else "medium"
                except OllamaError:
                    answer = (
                        "I found relevant PDF evidence, but the local Ollama model is "
                        "currently unavailable, so I could not generate a synthesized "
                        "answer. Start Ollama and confirm that the configured model is "
                        "installed, then try again."
                    )
                    confidence = "low"
            else:
                answer = (
                    f"The strongest matching evidence is on page {best['page_number']} of "
                    f"{best['filename']}. Testing excerpt: {excerpt}"
                )
                confidence = "high" if best["score"] >= 0.12 else "medium"

        self.chat_repository.add_message(session_id, "assistant", answer, sources)
        return {
            "answer": answer,
            "session_id": session_id,
            "confidence": confidence,
            "sources": sources,
        }

    def stream_query(
        self,
        document_ids: list[str],
        question: str,
        session_id: str | None,
        model: str | None = None,
        language: str = "auto",
    ):
        session_id = self.chat_repository.ensure_session(session_id, question)
        self.chat_repository.add_message(session_id, "user", question)
        if not document_ids or is_small_talk(question):
            yield {"type": "meta", "session_id": session_id, "sources": []}
            answer_parts = []
            try:
                for token in self.ollama_service.generate_conversation_stream(
                    self.chat_repository.get_messages(session_id), model, language
                ):
                    answer_parts.append(token)
                    yield {"type": "token", "content": token}
            except OllamaError as exc:
                yield {"type": "error", "message": str(exc)}
                return
            answer = "".join(answer_parts).strip()
            self.chat_repository.add_message(session_id, "assistant", answer, [])
            yield {"type": "done", "confidence": "high", "answer": answer}
            return

        retrieval_query = question
        if needs_multilingual_expansion(question, language):
            try:
                retrieval_query = self.ollama_service.expand_search_query(question, model)
            except OllamaError:
                pass
        matches = (
            self._document_overview_matches(document_ids)
            if is_summary_request(question)
            else self.retrieval_service.search(document_ids, retrieval_query)
        )
        sources = []
        for item in matches:
            image_name = Path(item["image_path"]).name
            excerpt = " ".join(item["text"].split())[:500]
            sources.append(
                {
                    "document_id": item["document_id"],
                    "filename": item["filename"],
                    "page_number": item["page_number"],
                    "evidence_url": f"/evidence/{item['document_id']}/{image_name}",
                    "score": item["score"],
                    "excerpt": excerpt or None,
                }
            )

        yield {"type": "meta", "session_id": session_id, "sources": sources}
        if not sources:
            answer = unknown_answer(language)
            yield {"type": "token", "content": answer}
            self.chat_repository.add_message(session_id, "assistant", answer, sources)
            yield {"type": "done", "confidence": "low", "answer": answer}
            return

        answer_parts = []
        confidence = "high" if sources[0]["score"] >= 0.12 else "medium"
        try:
            for token in self.ollama_service.generate_answer_stream(
                question, matches, model, language
            ):
                answer_parts.append(token)
                yield {"type": "token", "content": token}
        except OllamaError as exc:
            yield {"type": "error", "message": str(exc)}
            return

        answer = "".join(answer_parts).strip()
        self.chat_repository.add_message(session_id, "assistant", answer, sources)
        yield {"type": "done", "confidence": confidence, "answer": answer}
