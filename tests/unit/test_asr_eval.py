"""Unit tests for ASR word error rate evaluation (no faster-whisper required)."""

from pathlib import Path

import pytest

from ielts_coach.evaluation.asr import (
    AsrEvalReport,
    discover_asr_pairs,
    evaluate_asr,
    normalise_words,
    wer,
    word_edit_distance,
)
from ielts_coach.speaking.asr import Transcription
from ielts_coach.speaking.metrics import TimedWord


class ScriptedASR:
    """Fake ASR returning a pre-configured transcript per audio filename."""

    model_name = "fake-asr"

    def __init__(self, transcripts: dict[str, str]) -> None:
        self.transcripts = transcripts
        self.calls: list[Path] = []

    def transcribe(self, path: Path) -> Transcription:
        self.calls.append(path)
        text = self.transcripts[path.name]
        words = [TimedWord(w, i * 0.4, i * 0.4 + 0.3) for i, w in enumerate(text.split())]
        return Transcription(text=text, words=words, duration_seconds=max(1.0, len(words) * 0.4))


def test_normalise_words_lowercases_strips_punctuation_and_keeps_contractions() -> None:
    assert normalise_words("Hello, World! It's 2026 — isn’t it?") == [
        "hello",
        "world",
        "it's",
        "2026",
        "isn't",
        "it",
    ]


@pytest.mark.parametrize(
    ("ref", "hyp", "expected"),
    [
        (["a", "b", "c"], ["a", "b", "c"], 0),
        (["a", "b", "c"], ["a", "x", "c"], 1),
        (["a", "b"], ["a", "x", "b"], 1),
        (["a", "b", "c"], ["a", "c"], 1),
        ([], ["a", "b"], 2),
        (["a", "b"], [], 2),
    ],
)
def test_word_edit_distance(ref: list[str], hyp: list[str], expected: int) -> None:
    assert word_edit_distance(ref, hyp) == expected


def test_wer_exact_and_partial_match() -> None:
    assert wer("Hello, world!", "hello world") == (0, 2, 0.0)
    edits, ref_len, rate = wer("the quick brown fox", "the fast brown")
    assert edits == 2  # quick->fast, fox deleted
    assert ref_len == 4
    assert rate == pytest.approx(0.5)


def test_wer_rejects_empty_reference() -> None:
    with pytest.raises(ValueError, match="empty"):
        wer("...", "hello")


def test_discover_asr_pairs_finds_sorted_audio_and_transcripts(tmp_path: Path) -> None:
    (tmp_path / "b.mp3").write_bytes(b"mp3")
    (tmp_path / "b.txt").write_text("Second clip.", encoding="utf-8-sig")
    (tmp_path / "a.wav").write_bytes(b"wav")
    (tmp_path / "a.txt").write_text("First clip.", encoding="utf-8")
    (tmp_path / "notes.md").write_text("ignored", encoding="utf-8")

    pairs = discover_asr_pairs(tmp_path)

    assert [(p.name, t) for p, t in pairs] == [
        ("a.wav", "First clip."),
        ("b.mp3", "Second clip."),
    ]


def test_discover_asr_pairs_validates_errors(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        discover_asr_pairs(tmp_path / "missing")

    with pytest.raises(ValueError, match="no audio"):
        discover_asr_pairs(tmp_path)

    (tmp_path / "clip.wav").write_bytes(b"wav")
    with pytest.raises(ValueError, match="missing reference transcript"):
        discover_asr_pairs(tmp_path)

    (tmp_path / "clip.txt").write_text("   \n", encoding="utf-8")
    with pytest.raises(ValueError, match="empty"):
        discover_asr_pairs(tmp_path)


def test_evaluate_asr_computes_corpus_wer_and_markdown_table(tmp_path: Path) -> None:
    a_path = tmp_path / "a.wav"
    b_path = tmp_path / "b.wav"
    a_path.write_bytes(b"wav")
    b_path.write_bytes(b"wav")

    # File a: 2 ref words, 0 edits. File b: 4 ref words, 1 edit.
    # Overall WER must be 1 / 6 (weighted by ref words), not (0 + 0.25) / 2 = 0.125.
    asr = ScriptedASR({"a.wav": "hello world", "b.wav": "one two three five"})
    pairs = [(a_path, "Hello, world!"), (b_path, "one two three four")]

    report = evaluate_asr(pairs, asr)

    assert isinstance(report, AsrEvalReport)
    assert report.n == 2
    assert report.total_reference_words == 6
    assert report.total_edits == 1
    assert report.overall_wer == pytest.approx(1 / 6)

    table = report.format_markdown()
    assert "| File | Ref words | Edits | WER |" in table
    assert "| `a.wav` | 2 | 0 | 0.0% |" in table
    assert "| `b.wav` | 4 | 1 | 25.0% |" in table
    assert "| **Overall** | **6** | **1** | **16.7%** |" in table
