from __future__ import annotations

import json
import math
import re
from collections import Counter
from pathlib import Path

from app.config import settings
from app.repositories.document_repository import DocumentRepository
from app.services.vector_service import ChromaVectorService, VectorStoreError


TOKEN_PATTERN = re.compile(r"[\w\u0980-\u09FF]+", re.UNICODE)
STOP_WORDS = {
    "a", "an", "and", "are", "can", "could", "do", "does", "for", "from",
    "how", "i", "in", "is", "it", "of", "on", "please", "show", "tell",
    "the", "to", "what", "when", "where", "which", "who", "why", "with",
    "আমাকে", "আমি", "এবং", "এর", "এটা", "এটি", "কি", "কী", "কিভাবে", "কীভাবে",
    "করব", "করে", "করতে", "থেকে", "দিয়ে", "দিয়ে", "যায়", "যায়",
}


def tokenize(text: str) -> set[str]:
    return {
        token.lower()
        for token in TOKEN_PATTERN.findall(text)
        if len(token) > 1 and token.lower() not in STOP_WORDS
    }


class RetrievalService:
    def __init__(self, document_repository: DocumentRepository) -> None:
        self.document_repository = document_repository
        self.vector_service = ChromaVectorService()

    def search(self, document_ids: list[str], question: str) -> list[dict]:
        try:
            vector_matches = self.vector_service.search(
                document_ids, question, settings.retrieval_top_k
            )
            if vector_matches:
                return vector_matches
        except VectorStoreError:
            # Keep the existing BM25 retriever available during model download,
            # migration, or a local Chroma failure.
            pass

        query_tokens = tokenize(question)
        if not query_tokens:
            return []
        candidates: list[dict] = []

        for document_id in document_ids:
            document = self.document_repository.get(document_id)
            if not document or document.status != "ready":
                continue

            manifest_path = settings.index_dir / f"{document_id}_pages.json"
            if not manifest_path.exists():
                continue

            pages = json.loads(manifest_path.read_text(encoding="utf-8"))
            for page_index, page in enumerate(pages):
                start_index = max(0, page_index - 1)
                end_index = min(len(pages), page_index + 2)
                neighboring_pages = []
                if page_index + 1 < len(pages):
                    neighboring_pages.append(pages[page_index + 1])
                if page_index - 1 >= 0:
                    neighboring_pages.append(pages[page_index - 1])
                window_pages = [page, *neighboring_pages]
                text = "\n\n".join(
                    f"[Page {window_page['page_number']}]\n{window_page.get('text', '')}"
                    for window_page in window_pages
                    if window_page.get("text", "").strip()
                )
                tokens = [
                    token.lower()
                    for token in TOKEN_PATTERN.findall(text)
                    if len(token) > 1
                ]
                candidates.append(
                    {
                        "document_id": document.id,
                        "filename": document.filename,
                        "page_number": page["page_number"],
                        "image_path": page["image_path"],
                        "text": text,
                        "tokens": tokens,
                        "term_counts": Counter(tokens),
                    }
                )

        if not candidates:
            return []

        document_frequency = Counter()
        for item in candidates:
            for token in query_tokens & set(item["tokens"]):
                document_frequency[token] += 1

        page_count = len(candidates)
        average_length = sum(len(item["tokens"]) for item in candidates) / page_count
        k1 = 1.5
        b = 0.75
        ordered_query_tokens = [
            token.lower()
            for token in TOKEN_PATTERN.findall(question)
            if len(token) > 1 and token.lower() not in STOP_WORDS
        ]
        query_bigrams = [
            f"{ordered_query_tokens[index]} {ordered_query_tokens[index + 1]}"
            for index in range(len(ordered_query_tokens) - 1)
        ]
        module_match = re.search(
            r"\b(?:from|in|under)\s+([a-z][a-z0-9 &/_-]{2,60}?)(?:\s+module)?(?:\?|$)",
            question.lower().strip(),
        )
        qualified_phrase = module_match.group(1).strip() if module_match else ""
        results: list[dict] = []
        for item in candidates:
            page_length = max(len(item["tokens"]), 1)
            bm25_score = 0.0
            for token in query_tokens:
                frequency = item["term_counts"].get(token, 0)
                if not frequency:
                    continue
                frequency_in_pages = document_frequency.get(token, 0)
                inverse_document_frequency = math.log(
                    1 + (page_count - frequency_in_pages + 0.5) / (frequency_in_pages + 0.5)
                )
                denominator = frequency + k1 * (
                    1 - b + b * page_length / max(average_length, 1)
                )
                bm25_score += inverse_document_frequency * (
                    frequency * (k1 + 1) / denominator
                )

            normalized_page_text = " ".join(
                token.lower() for token in TOKEN_PATTERN.findall(item["text"])
            )
            for phrase in query_bigrams:
                if phrase in normalized_page_text:
                    bm25_score += 3.0
            if qualified_phrase and qualified_phrase in normalized_page_text:
                bm25_score += 15.0

            if bm25_score <= 0:
                continue
            normalized_score = bm25_score / (bm25_score + 5.0)
            results.append(
                {
                    "document_id": item["document_id"],
                    "filename": item["filename"],
                    "page_number": item["page_number"],
                    "image_path": item["image_path"],
                    "score": round(normalized_score, 5),
                    "text": item["text"],
                }
            )

        results.sort(key=lambda item: item["score"], reverse=True)
        return results[: settings.retrieval_top_k]
