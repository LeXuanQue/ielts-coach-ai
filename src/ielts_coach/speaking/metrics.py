"""Fluency metrics computed in code from ASR word timestamps (docs/SPEC.md §14.4)."""

import re
from dataclasses import dataclass

from ielts_coach.schemas import SpeakingMetrics

PAUSE_THRESHOLD_SECONDS = 0.5
FILLERS = frozenset({"um", "uh", "er", "erm", "hmm"})
_TOKEN = re.compile(r"[a-z]+(?:'[a-z]+)?")


@dataclass(frozen=True)
class TimedWord:
    """One recognised word with its start/end time in seconds."""

    text: str
    start: float
    end: float


def _tokens(text: str) -> list[str]:
    return _TOKEN.findall(text.lower())


def compute_metrics(
    words: list[TimedWord],
    duration_seconds: float,
    pause_threshold: float = PAUSE_THRESHOLD_SECONDS,
) -> SpeakingMetrics:
    """Duration, speech rate, pauses, fillers and type-token ratio for one recording."""
    tokens = [token for word in words for token in _tokens(word.text)]
    word_count = len(tokens)
    gaps = [
        round(current.start - previous.end, 3)
        for previous, current in zip(words, words[1:], strict=False)
        if current.start - previous.end >= pause_threshold
    ]
    fillers = sum(1 for token in tokens if token in FILLERS)
    content = [token for token in tokens if token not in FILLERS]
    duration = max(0.0, duration_seconds)
    return SpeakingMetrics(
        duration_seconds=round(duration, 2),
        word_count=word_count,
        words_per_minute=round(word_count / duration * 60, 1) if duration > 0 else 0.0,
        pause_count=len(gaps),
        longest_pause_seconds=max(gaps, default=0.0),
        filler_count=fillers,
        filler_ratio=round(fillers / word_count, 3) if word_count else 0.0,
        type_token_ratio=round(len(set(content)) / len(content), 3) if content else 0.0,
    )
