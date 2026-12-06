"""Fluency metrics are computed in code (docs/SPEC.md §14.4)."""

from ielts_coach.speaking.metrics import TimedWord, compute_metrics


def words(*spec: tuple[str, float, float]) -> list[TimedWord]:
    return [TimedWord(text, start, end) for text, start, end in spec]


def test_metrics_count_pauses_fillers_and_rate() -> None:
    timed = words(
        ("I", 0.0, 0.2),
        ("um", 0.3, 0.5),
        ("live", 1.5, 1.8),  # 1.0 s gap -> pause
        ("in", 1.9, 2.0),
        ("Hanoi.", 2.1, 2.6),
        ("I", 3.2, 3.3),  # 0.6 s gap -> pause
        ("live", 3.4, 3.6),
    )

    m = compute_metrics(timed, duration_seconds=6.0)

    assert m.word_count == 7
    assert m.words_per_minute == 70.0
    assert m.pause_count == 2
    assert m.longest_pause_seconds == 1.0
    assert m.filler_count == 1
    assert m.filler_ratio == round(1 / 7, 3)
    assert m.type_token_ratio == round(4 / 6, 3)  # i, live, in, hanoi over 6 content tokens


def test_empty_recording_gives_zero_metrics() -> None:
    m = compute_metrics([], duration_seconds=0)

    assert m.word_count == 0
    assert m.words_per_minute == 0
    assert m.pause_count == 0
    assert m.type_token_ratio == 0
