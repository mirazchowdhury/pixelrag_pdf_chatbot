from __future__ import annotations

import json
import re
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from app.config import settings


class OllamaError(RuntimeError):
    pass


class OllamaService:
    @staticmethod
    def _conversation_messages(
        history: list[dict], language: str = "auto"
    ) -> list[dict]:
        language_rule = {
            "bn": "সবসময় স্বাভাবিক ও প্রাঞ্জল বাংলায় উত্তর দিন।",
            "en": "Always reply in natural English.",
            "banglish": (
                "Always reply in natural Banglish using Latin letters; do not use Bengali script."
            ),
            "auto": (
                "Match the user's language: Bengali script for Bengali, English for English, "
                "and natural Latin-letter Banglish for Banglish."
            ),
        }.get(language, "Match the user's language.")
        messages = [{
            "role": "system",
            "content": (
                "You are a friendly multilingual chatbot and PDF assistant. Handle greetings "
                "and everyday conversation naturally and briefly. Do not claim that a reply "
                "came from a PDF unless PDF evidence was provided. " + language_rule
            ),
        }]
        for item in history[-10:]:
            if item.get("role") in {"user", "assistant"} and item.get("content"):
                messages.append({"role": item["role"], "content": item["content"]})
        return messages

    def generate_conversation(
        self,
        history: list[dict],
        model: str | None = None,
        language: str = "auto",
    ) -> str:
        return self._chat(
            self._conversation_messages(history, language),
            temperature=0.4,
            model=model,
            num_predict=256,
            num_ctx=2048,
        )

    def generate_conversation_stream(
        self,
        history: list[dict],
        model: str | None = None,
        language: str = "auto",
    ):
        yield from self._chat_stream(
            self._conversation_messages(history, language),
            temperature=0.4,
            model=model,
            num_predict=256,
            num_ctx=2048,
        )

    def resolve_model(self, model: str | None = None) -> str:
        requested_model = model or settings.ollama_model
        blocked_models = {
            item.strip()
            for item in settings.ollama_blocked_models.split(",")
            if item.strip()
        }
        return settings.ollama_model if requested_model in blocked_models else requested_model

    def list_models(self) -> list[str]:
        request = Request(f"{settings.ollama_base_url}/api/tags", method="GET")
        try:
            with urlopen(request, timeout=10) as response:
                result = json.loads(response.read().decode("utf-8"))
        except (HTTPError, URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
            raise OllamaError(f"Cannot load Ollama models: {exc}") from exc
        blocked_models = {
            item.strip()
            for item in settings.ollama_blocked_models.split(",")
            if item.strip()
        }
        return sorted(
            item["name"]
            for item in result.get("models", [])
            if item.get("name") and item["name"] not in blocked_models
        )

    def _chat(
        self,
        messages: list[dict],
        temperature: float = 0.1,
        model: str | None = None,
        num_predict: int | None = None,
        num_ctx: int | None = None,
    ) -> str:
        payload = json.dumps(
            {
                "model": self.resolve_model(model),
                "stream": False,
                "think": False,
                "keep_alive": settings.ollama_keep_alive,
                "messages": messages,
                "options": {
                    "temperature": temperature,
                    "num_ctx": num_ctx or settings.ollama_num_ctx,
                    "num_predict": num_predict or settings.ollama_num_predict,
                },
            }
        ).encode("utf-8")
        request = Request(
            f"{settings.ollama_base_url}/api/chat",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        try:
            with urlopen(request, timeout=settings.ollama_timeout_seconds) as response:
                result = json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise OllamaError(f"Ollama returned HTTP {exc.code}: {detail}") from exc
        except (URLError, TimeoutError, OSError) as exc:
            raise OllamaError(f"Cannot reach Ollama: {exc}") from exc
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise OllamaError("Ollama returned an invalid response.") from exc

        answer = result.get("message", {}).get("content", "").strip()
        if not answer:
            raise OllamaError("Ollama returned an empty answer.")
        return answer

    def warmup(self, model: str | None = None) -> None:
        self._chat(
            [
                {"role": "system", "content": "Answer directly."},
                {"role": "user", "content": "Reply only: ready"},
            ],
            temperature=0.0,
            model=model,
            num_predict=8,
        )

    def _chat_stream(
        self,
        messages: list[dict],
        temperature: float = 0.1,
        model: str | None = None,
        num_predict: int | None = None,
        num_ctx: int | None = None,
        allow_continuation: bool = True,
    ):
        payload = json.dumps(
            {
                "model": self.resolve_model(model),
                "stream": True,
                "think": False,
                "keep_alive": settings.ollama_keep_alive,
                "messages": messages,
                "options": {
                    "temperature": temperature,
                    "num_ctx": num_ctx or settings.ollama_num_ctx,
                    "num_predict": num_predict or settings.ollama_num_predict,
                },
            }
        ).encode("utf-8")
        request = Request(
            f"{settings.ollama_base_url}/api/chat",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        generated_parts: list[str] = []
        done_reason = ""
        try:
            with urlopen(request, timeout=settings.ollama_timeout_seconds) as response:
                for raw_line in response:
                    if not raw_line.strip():
                        continue
                    result = json.loads(raw_line.decode("utf-8"))
                    content = result.get("message", {}).get("content", "")
                    if content:
                        generated_parts.append(content)
                        yield content
                    if result.get("done"):
                        done_reason = result.get("done_reason", "")
        except HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise OllamaError(f"Ollama returned HTTP {exc.code}: {detail}") from exc
        except (URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
            raise OllamaError(f"Ollama streaming failed: {exc}") from exc

        generated_text = "".join(generated_parts).strip()
        if allow_continuation and done_reason == "length" and generated_text:
            continuation_messages = messages + [
                {"role": "assistant", "content": generated_text},
                {
                    "role": "user",
                    "content": (
                        "Continue from the exact point where the answer stopped. Complete the "
                        "unfinished sentence and remaining answer concisely. Do not repeat any "
                        "text already written. Return only the continuation."
                    ),
                },
            ]
            yield from self._chat_stream(
                continuation_messages,
                temperature=temperature,
                model=model,
                num_predict=256,
                num_ctx=num_ctx,
                allow_continuation=False,
            )

    def _answer_messages(
        self, question: str, matches: list[dict], language: str = "auto"
    ) -> list[dict]:
        context_parts = []
        for item in matches:
            text = " ".join(item.get("text", "").split())[:2500]
            if text:
                if item.get("overview_context"):
                    context_parts.append(
                        f"Document-wide context from {item['filename']}:\n{text}"
                    )
                else:
                    context_parts.append(
                        "Source: {filename}, page {page_number}\n{text}".format(
                            filename=item["filename"],
                            page_number=item["page_number"],
                            text=text,
                        )
                    )
        if not context_parts:
            raise OllamaError("The retrieved pages contain no extractable text.")

        language_rules = {
            "bn": (
                "উত্তরটি প্রাঞ্জল, স্বাভাবিক ও ব্যাকরণগতভাবে সঠিক বাংলায় লিখুন। "
                "অপ্রয়োজনীয় ইংরেজি বাক্য ব্যবহার করবেন না। প্রয়োজনীয় technical term প্রথমবার "
                "বাংলা অর্থসহ English-এ বন্ধনীর মধ্যে লিখতে পারেন। যেমন: অপটিক্যাল ক্যারেক্টার "
                "রিকগনিশন (OCR)।"
            ),
            "en": "Reply in natural English.",
            "banglish": (
                "Natural conversational Banglish-e answer din: Bangla bhasha Latin/English "
                "letter diye likhben. Kono Bengali script use korben na. Word-by-word awkward "
                "transliteration korben na; ekjon Bangladeshi jevabe chat-e lekhe sevabe likhben. "
                "Technical term English-e rakhben. Udahoron style: 'OCR holo emon ekta technology "
                "jeta image ba scanned document theke lekha identify kore editable text-e convert kore.'"
            ),
            "auto": (
                "Detect the user's language. Reply in Bengali script for Bengali, English "
                "for English, and Banglish (Bengali in Latin letters) for Banglish."
            ),
        }
        prompt = (
            "Understand the PDF context and write a direct, synthesized answer to the "
            "user's question in your own words. Do not merely copy or repeat a source "
            "paragraph. Combine relevant facts when needed, explain naturally, and omit "
            "unrelated headers, URLs, and timestamps. Use only facts supported by the PDF "
            "context. Do not combine steps from different modules or similarly named "
            "workflows. If the question could refer to multiple workflows, briefly list the "
            "distinct options with their module names and ask the user which one they mean. "
            "If the answer is missing, say so clearly. Return only the final user-facing "
            "answer. Never describe your reasoning, prompt, language choice, evidence-analysis "
            "process, or what you are about to do. For a document-summary request, cover the "
            "document's overall purpose, intended users, major sections/modules, principal "
            "workflows, and important operational notes instead of focusing on one section. "
            "For summaries, cite only the explicit [Page N] markers inside the context, use "
            "compact bullets, and finish with a short conclusion. "
            f"{language_rules.get(language, language_rules['auto'])} "
            "Use the level of detail requested by the user. For how-to questions, include all "
            "supported steps in a clear numbered list; for explanations and summaries, cover "
            "all important supported points without filler. Cite supporting pages using "
            "[page N]. Finish every answer with a complete sentence.\n\n"
            f"Question: {question}\n\nPDF context:\n"
            + "\n\n".join(context_parts)
        )
        return [
            {
                "role": "system",
                "content": (
                    "You are a multilingual grounded PDF assistant fluent in standard "
                    "Bangladeshi Bengali, English, and natural conversational Banglish. "
                    "Synthesize evidence in your own words and strictly follow the selected "
                    "output language and script."
                ),
            },
            {"role": "user", "content": prompt},
        ]

    def generate_answer(
        self,
        question: str,
        matches: list[dict],
        model: str | None = None,
        language: str = "auto",
    ) -> str:
        summary_request = bool(
            re.search(r"summary|summarize|summarise|overview|সারাংশ|সংক্ষেপ|সামারি", question, re.I)
        )
        return self._chat(
            self._answer_messages(question, matches, language),
            model=model,
            num_predict=1200 if summary_request else None,
            num_ctx=4096 if summary_request else None,
        )

    def generate_answer_stream(
        self,
        question: str,
        matches: list[dict],
        model: str | None = None,
        language: str = "auto",
    ):
        summary_request = bool(
            re.search(r"summary|summarize|summarise|overview|সারাংশ|সংক্ষেপ|সামারি", question, re.I)
        )
        yield from self._chat_stream(
            self._answer_messages(question, matches, language),
            model=model,
            num_predict=1200 if summary_request else None,
            num_ctx=4096 if summary_request else None,
        )

    def expand_search_query(
        self, question: str, model: str | None = None
    ) -> str:
        expansion = self._chat(
            [
                {
                    "role": "system",
                    "content": (
                        "Generate compact search keywords for PDF retrieval. Support Bengali, "
                        "English, and Banglish. Return keywords only, without explanation."
                    ),
                },
                {
                    "role": "user",
                    "content": (
                        "Extract the important terms from this question and provide equivalent "
                        "English and Bengali terms when applicable. Keep the original terms too. "
                        f"Question: {question}"
                    ),
                },
            ],
            temperature=0.0,
            model=model,
            num_predict=48,
        )
        return f"{question} {expansion}"

    def transliterate_banglish(
        self, bengali_text: str, model: str | None = None
    ) -> str:
        return self._chat(
            [
                {
                    "role": "system",
                    "content": (
                        "Transliterate Bengali script into natural Banglish using Latin "
                        "letters. Preserve meaning exactly. Return only the transliteration."
                    ),
                },
                {"role": "user", "content": bengali_text},
            ],
            temperature=0.0,
            model=model,
            num_predict=180,
        )

    def summarize_chunk(
        self, text: str, page_range: str, model: str | None = None
    ) -> str:
        return self._chat(
            [
                {
                    "role": "system",
                    "content": "You summarize PDF sections accurately using only supplied text.",
                },
                {
                    "role": "user",
                    "content": (
                        f"Summarize this Docling-structured PDF content ({page_range}). Preserve "
                        "its heading hierarchy, lists, procedures, table facts, definitions, "
                        "arguments, results, and conclusions. Ignore repeated headers, URLs, "
                        f"and timestamps. Preserve available page references.\n\n{text}"
                    ),
                },
            ],
            model=model,
        )

    def create_readme(
        self, filename: str, section_summaries: list[str], model: str | None = None
    ) -> str:
        return self._chat(
            [
                {
                    "role": "system",
                    "content": "You create accurate, readable Markdown summaries of PDFs.",
                },
                {
                    "role": "user",
                    "content": (
                        f"Create a polished README.md summary for the PDF '{filename}' from "
                        "the section summaries below. Use Markdown with a title, Overview, "
                        "Key Points, Detailed Summary, and Conclusion. Preserve page citations. "
                        "Do not mention this prompt or invent facts. Return Markdown only.\n\n"
                        + "\n\n".join(section_summaries)
                    ),
                },
            ],
            model=model,
        )
