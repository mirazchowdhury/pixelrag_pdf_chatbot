from __future__ import annotations

import threading
from pathlib import Path

from app.config import settings


class SpeechRecognitionError(RuntimeError):
    pass


class SpeechService:
    _model = None
    _model_lock = threading.Lock()

    def _load_model(self):
        if self.__class__._model is not None:
            return self.__class__._model
        with self.__class__._model_lock:
            if self.__class__._model is not None:
                return self.__class__._model
            try:
                import ctranslate2
                from faster_whisper import WhisperModel
            except ImportError as exc:
                raise SpeechRecognitionError(
                    "faster-whisper is not installed. Run: pip install faster-whisper"
                ) from exc

            device = settings.whisper_device
            if device == "auto":
                device = "cuda" if ctranslate2.get_cuda_device_count() > 0 else "cpu"
            compute_type = settings.whisper_compute_type
            if compute_type == "auto":
                compute_type = "int8_float16" if device == "cuda" else "int8"
            try:
                self.__class__._model = WhisperModel(
                    settings.whisper_model,
                    device=device,
                    compute_type=compute_type,
                )
            except Exception as exc:
                raise SpeechRecognitionError(f"Could not load Whisper: {exc}") from exc
        return self.__class__._model

    def transcribe(self, audio_path: Path, language_mode: str = "auto") -> dict:
        model = self._load_model()
        whisper_language = None
        if language_mode in {"bn", "banglish"}:
            whisper_language = "bn"
        elif language_mode == "en":
            whisper_language = "en"
        try:
            segments, info = model.transcribe(
                str(audio_path),
                language=whisper_language,
                task="transcribe",
                beam_size=5,
                vad_filter=True,
                condition_on_previous_text=True,
            )
            text = " ".join(segment.text.strip() for segment in segments).strip()
        except Exception as exc:
            raise SpeechRecognitionError(f"Whisper transcription failed: {exc}") from exc
        if not text:
            raise SpeechRecognitionError("No clear speech was detected in the recording.")
        return {
            "text": text,
            "detected_language": getattr(info, "language", whisper_language or "unknown"),
        }
