"""Speech recognition evaluation: word error rate against reference transcripts."""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from ielts_coach.speaking.asr import ASR

AUDIO_EXTENSIONS = frozenset({".wav", ".mp3", ".m4a", ".webm", ".ogg"})
_WORD_RE = re.compile(r"[a-z0-9]+(?:'[a-z0-9]+)*")

_CONTRACTIONS: dict[str, str] = {
    "it's": "it is",
    "i'm": "i am",
    "don't": "do not",
    "can't": "cannot",
    "we're": "we are",
    "they're": "they are",
    "that's": "that is",
    "there's": "there is",
    "isn't": "is not",
    "aren't": "are not",
    "wasn't": "was not",
    "weren't": "were not",
    "i'll": "i will",
    "i've": "i have",
    "you're": "you are",
}
_CONTRACTION_RE = re.compile(r"\b(" + "|".join(re.escape(key) for key in _CONTRACTIONS) + r")\b")

_ONES = (
    "zero",
    "one",
    "two",
    "three",
    "four",
    "five",
    "six",
    "seven",
    "eight",
    "nine",
    "ten",
    "eleven",
    "twelve",
    "thirteen",
    "fourteen",
    "fifteen",
    "sixteen",
    "seventeen",
    "eighteen",
    "nineteen",
)
_TENS = ("", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety")


def _number_to_words(n: int) -> list[str]:
    if n < 20:
        return [_ONES[n]]
    tens, ones = divmod(n, 10)
    return [_TENS[tens]] if ones == 0 else [_TENS[tens], _ONES[ones]]


def normalise_words(text: str) -> list[str]:
    """Lowercase, expand contractions/small numbers, strip punctuation and return tokens."""
    cleaned = text.replace("’", "'").lower()
    expanded = _CONTRACTION_RE.sub(lambda match: _CONTRACTIONS[match.group(1)], cleaned)
    tokens: list[str] = []
    for token in _WORD_RE.findall(expanded):
        if token.isdigit():
            value = int(token)
            if 0 <= value <= 99:
                tokens.extend(_number_to_words(value))
                continue
        tokens.append(token)
    return tokens


def word_edit_distance(reference: Sequence[str], hypothesis: Sequence[str]) -> int:
    """Levenshtein edit distance (insert, delete, substitute) on word sequences."""
    if len(reference) < len(hypothesis):
        reference, hypothesis = hypothesis, reference
    previous = list(range(len(hypothesis) + 1))
    for i, ref_word in enumerate(reference, start=1):
        current = [i]
        for j, hyp_word in enumerate(hypothesis, start=1):
            cost = 0 if ref_word == hyp_word else 1
            current.append(min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + cost))
        previous = current
    return previous[-1]


def wer(reference: str, hypothesis: str) -> tuple[int, int, float]:
    """Return ``(edits, reference_word_count, word_error_rate)`` after normalisation."""
    ref_words = normalise_words(reference)
    if not ref_words:
        raise ValueError("reference transcript is empty after normalisation")
    hyp_words = normalise_words(hypothesis)
    edits = word_edit_distance(ref_words, hyp_words)
    return edits, len(ref_words), edits / len(ref_words)


def discover_asr_pairs(audio_dir: Path) -> list[tuple[Path, str]]:
    """Pair every audio file in ``audio_dir`` with its ``<name>.txt`` reference transcript."""
    if not audio_dir.is_dir():
        raise FileNotFoundError(f"audio directory not found: {audio_dir}")

    audio_files = sorted(
        p for p in audio_dir.iterdir() if p.is_file() and p.suffix.lower() in AUDIO_EXTENSIONS
    )
    if not audio_files:
        raise ValueError(f"no audio files found in {audio_dir}")

    pairs: list[tuple[Path, str]] = []
    for audio_path in audio_files:
        txt_path = audio_path.with_suffix(".txt")
        if not txt_path.is_file():
            raise ValueError(
                f"missing reference transcript {txt_path.name!r} for {audio_path.name}"
            )
        transcript = txt_path.read_text(encoding="utf-8-sig").strip()
        if not normalise_words(transcript):
            raise ValueError(f"reference transcript {txt_path.name!r} is empty")
        pairs.append((audio_path, transcript))
    return pairs


@dataclass(frozen=True)
class AsrOutcome:
    """Word error rate for one recording."""

    file: str
    reference_words: int
    edits: int
    wer: float
    hypothesis: str


@dataclass(frozen=True)
class AsrEvalReport:
    """Per-file and corpus-wide WER across a set of recordings."""

    model_name: str
    outcomes: tuple[AsrOutcome, ...]

    @property
    def n(self) -> int:
        return len(self.outcomes)

    @property
    def total_reference_words(self) -> int:
        return sum(o.reference_words for o in self.outcomes)

    @property
    def total_edits(self) -> int:
        return sum(o.edits for o in self.outcomes)

    @property
    def overall_wer(self) -> float:
        return self.total_edits / self.total_reference_words

    def format_markdown(self) -> str:
        """Render a markdown table ready to paste into docs/REPORT.md §4.4."""
        lines = [
            f"ASR model: `{self.model_name}` ({self.n} file(s))",
            "",
            "| File | Ref words | Edits | WER |",
            "|---|---|---|---|",
        ]
        for o in self.outcomes:
            lines.append(f"| `{o.file}` | {o.reference_words} | {o.edits} | {o.wer * 100:.1f}% |")
        lines.append(
            f"| **Overall** | **{self.total_reference_words}** | **{self.total_edits}** "
            f"| **{self.overall_wer * 100:.1f}%** |"
        )
        return "\n".join(lines)


def evaluate_asr(pairs: Sequence[tuple[Path, str]], asr: ASR) -> AsrEvalReport:
    """Transcribe every recording in ``pairs`` with ``asr`` and score WER against the reference."""
    if not pairs:
        raise ValueError("evaluate_asr needs at least one recording")

    outcomes: list[AsrOutcome] = []
    for audio_path, reference in pairs:
        result = asr.transcribe(audio_path)
        edits, ref_words, rate = wer(reference, result.text)
        outcomes.append(
            AsrOutcome(
                file=audio_path.name,
                reference_words=ref_words,
                edits=edits,
                wer=rate,
                hypothesis=result.text,
            )
        )
    return AsrEvalReport(model_name=asr.model_name, outcomes=tuple(outcomes))
