from __future__ import annotations

import re
import json
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from app.config import settings


PAGE_HEADING = re.compile(r"(?im)^#{1,6}\s+Page\s+(\d+)\s*$")


class VectorStoreError(RuntimeError):
    pass


class ChromaVectorService:
    def __init__(self) -> None:
        self._client = None
        self._collection = None

    def _get_collection(self):
        if self._collection is not None:
            return self._collection
        try:
            import chromadb
            from chromadb.config import Settings

            self._client = chromadb.PersistentClient(
                path=str(settings.chroma_dir),
                settings=Settings(anonymized_telemetry=False),
            )
            self._collection = self._client.get_or_create_collection(
                name=settings.chroma_collection,
                metadata={"hnsw:space": "cosine"},
            )
            return self._collection
        except Exception as exc:
            raise VectorStoreError(f"Cannot initialize ChromaDB: {exc}") from exc

    def _embed(self, texts: list[str], prefix: str) -> list[list[float]]:
        if prefix == "query":
            prepared = [
                "Instruct: Retrieve passages from the selected PDF that answer the user's "
                f"question. Support Bengali, English, and Banglish.\nQuery: {text}"
                for text in texts
            ]
        else:
            prepared = texts
        payload = json.dumps(
            {
                "model": settings.embedding_model,
                "input": prepared,
                "truncate": True,
                "keep_alive": settings.ollama_keep_alive,
            }
        ).encode("utf-8")
        request = Request(
            f"{settings.ollama_base_url}/api/embed",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urlopen(request, timeout=settings.ollama_timeout_seconds) as response:
                result = json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise VectorStoreError(
                f"Ollama embedding request returned HTTP {exc.code}: {detail}"
            ) from exc
        except (URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
            raise VectorStoreError(f"Cannot generate Ollama embeddings: {exc}") from exc
        embeddings = result.get("embeddings") or []
        if len(embeddings) != len(texts):
            raise VectorStoreError("Ollama returned an invalid embedding batch.")
        return embeddings

    @staticmethod
    def _split_with_overlap(text: str, size: int = 1400, overlap: int = 220):
        start = 0
        while start < len(text):
            end = min(len(text), start + size)
            if end < len(text):
                boundary = text.rfind("\n", start + size // 2, end)
                if boundary > start:
                    end = boundary
            chunk = text[start:end].strip()
            if chunk:
                yield chunk
            if end >= len(text):
                break
            start = max(end - overlap, start + 1)

    def _chunks_from_structured_markdown(
        self, structured_path: Path, page_manifest: list[dict]
    ) -> list[dict]:
        markdown = structured_path.read_text(encoding="utf-8")
        matches = list(PAGE_HEADING.finditer(markdown))
        page_lookup = {int(page["page_number"]): page for page in page_manifest}
        chunks = []
        for index, match in enumerate(matches):
            page_number = int(match.group(1))
            end = matches[index + 1].start() if index + 1 < len(matches) else len(markdown)
            page_text = markdown[match.end():end].strip()
            page = page_lookup.get(page_number, {})
            for chunk_index, chunk in enumerate(self._split_with_overlap(page_text)):
                chunks.append(
                    {
                        "page_number": page_number,
                        "chunk_index": chunk_index,
                        "image_path": page.get("image_path", ""),
                        "text": f"[Page {page_number}]\n{chunk}",
                    }
                )
        return chunks

    def index_document(
        self,
        document_id: str,
        filename: str,
        structured_path: Path,
        page_manifest: list[dict],
    ) -> int:
        chunks = self._chunks_from_structured_markdown(structured_path, page_manifest)
        if not chunks:
            raise VectorStoreError("Docling structured content produced no indexable chunks.")
        collection = self._get_collection()
        try:
            collection.delete(where={"document_id": document_id})
            batch_size = max(1, settings.embedding_batch_size)
            for start in range(0, len(chunks), batch_size):
                batch = chunks[start:start + batch_size]
                documents = [item["text"] for item in batch]
                collection.upsert(
                    ids=[
                        f"{document_id}:p{item['page_number']}:c{item['chunk_index']}"
                        for item in batch
                    ],
                    documents=documents,
                    embeddings=self._embed(documents, "passage"),
                    metadatas=[
                        {
                            "document_id": document_id,
                            "filename": filename,
                            "page_number": item["page_number"],
                            "image_path": item["image_path"],
                        }
                        for item in batch
                    ],
                )
        except Exception as exc:
            raise VectorStoreError(f"Cannot index document in ChromaDB: {exc}") from exc
        return len(chunks)

    def warmup_embedding(self) -> int:
        embedding = self._embed(["PDF retrieval warmup"], "passage")[0]
        return len(embedding)

    def search(self, document_ids: list[str], question: str, top_k: int) -> list[dict]:
        if not document_ids:
            return []
        collection = self._get_collection()
        where = (
            {"document_id": document_ids[0]}
            if len(document_ids) == 1
            else {"document_id": {"$in": document_ids}}
        )
        try:
            result = collection.query(
                query_embeddings=self._embed([question], "query"),
                n_results=max(top_k * 2, top_k),
                where=where,
                include=["documents", "metadatas", "distances"],
            )
        except Exception as exc:
            raise VectorStoreError(f"ChromaDB query failed: {exc}") from exc

        matches = []
        documents = (result.get("documents") or [[]])[0]
        metadatas = (result.get("metadatas") or [[]])[0]
        distances = (result.get("distances") or [[]])[0]
        seen_pages: set[tuple[str, int]] = set()
        for text, metadata, distance in zip(documents, metadatas, distances):
            score = max(0.0, 1.0 - float(distance))
            if score < settings.embedding_min_score:
                continue
            page_key = (metadata["document_id"], int(metadata["page_number"]))
            if page_key in seen_pages:
                continue
            seen_pages.add(page_key)
            matches.append(
                {
                    "document_id": metadata["document_id"],
                    "filename": metadata["filename"],
                    "page_number": int(metadata["page_number"]),
                    "image_path": metadata.get("image_path", ""),
                    "score": round(score, 5),
                    "text": text,
                }
            )
        return matches[:top_k]

    def delete_document(self, document_id: str) -> None:
        try:
            self._get_collection().delete(where={"document_id": document_id})
        except VectorStoreError:
            return

    def count_document_chunks(self, document_id: str) -> int:
        try:
            result = self._get_collection().get(
                where={"document_id": document_id}, include=[]
            )
            return len(result.get("ids") or [])
        except Exception:
            return 0
