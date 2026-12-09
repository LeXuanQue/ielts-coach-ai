"""Speech recognition with faster-whisper (optional dependency: ``uv sync --extra speaking``)."""

import logging
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Protocol

from ielts_coach.speaking.metrics import TimedWord

logger = logging.getLogger(__name__)


class ASRError(Exception):
    """Transcription failed or found no speech (maps to HTTP 502 ``asr_failed``)."""


class ASRUnavailableError(ASRError):
    """faster-whisper is not installed or its model cannot be loaded (maps to HTTP 503)."""


@dataclass(frozen=True)
class Transcription:
    text: str
    words: list[TimedWord]
    duration_seconds: float


class ASR(Protocol):
    model_name: str

    def transcribe(self, path: Path) -> Transcription: ...


class WhisperASR:
    """faster-whisper on CPU, English forced, word timestamps on; loads lazily on first call."""

    def __init__(self, model_size: str = "base.en") -> None:
        self._model_size = model_size
        self.model_name = f"faster-whisper-{model_size}"
        self._model: Any = None

    def _get_model(self) -> Any:
        if self._model is None:
            try:
                from faster_whisper import WhisperModel
            except ImportError as exc:  # pragma: no cover - depends on the optional extra
                raise ASRUnavailableError(
                    "faster-whisper is not installed; run `uv sync --extra speaking`"
                ) from exc
            try:
                self._model = WhisperModel(self._model_size, device="cpu", compute_type="int8")
            except Exception as exc:  # noqa: BLE001 - download, disk or model-name failures
                logger.error("Could not load Whisper model %r: %s", self._model_size, exc)
                raise ASRUnavailableError(
                    "The speech model could not be loaded; the server log has details."
                ) from exc
        return self._model

    def transcribe(self, path: Path) -> Transcription:
        model = self._get_model()
        try:
            segments, info = model.transcribe(
                str(path), language="en", word_timestamps=True, vad_filter=False
            )
            words = [
                TimedWord(text=w.word.strip(), start=float(w.start), end=float(w.end))
                for segment in segments
                for w in (segment.words or [])
            ]
        except Exception as exc:  # noqa: BLE001 - any decoder error is an ASR failure
            raise ASRError(f"transcription failed: {exc}") from exc
        text = " ".join(word.text for word in words).strip()
        if not text:
            raise ASRError("no speech was recognised in the recording")
        return Transcription(text=text, words=words, duration_seconds=float(info.duration))


@lru_cache
def get_whisper(model_size: str) -> WhisperASR:
    """Load the model once per process."""
    return WhisperASR(model_size)
