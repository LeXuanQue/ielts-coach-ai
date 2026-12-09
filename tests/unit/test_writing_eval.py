"""Unit tests for Writing grader accuracy and stability evaluation."""

import json
from pathlib import Path

import pytest

from ielts_coach.evaluation.writing import (
    MIN_MEANINGFUL_ESSAYS,
    WritingEvalEssay,
    evaluate_stability,
    evaluate_writing,
    load_writing_essays,
)
from tests.unit.test_writing_grader import ESSAY, FakeRubricLLM, criterion, reply


def _make_essay_dict(**overrides: object) -> dict[str, object]:
    base: dict[str, object] = {
        "prompt_text": "Should university education be free?",
        "min_words": 250,
        "essay": ESSAY,
        "human_band": 6.5,
    }
    return {**base, **overrides}


def _make_essay(**overrides: object) -> WritingEvalEssay:
    return WritingEvalEssay.model_validate(_make_essay_dict(**overrides))


def _band_reply(band: float) -> str:
    quote = "educated citizens earn more and pay more taxes"
    return reply(
        criteria={
            "task_response": criterion(band, [quote]),
            "coherence_cohesion": criterion(band),
            "lexical_resource": criterion(band),
            "grammatical_range_accuracy": criterion(band),
        }
    )


def test_load_writing_essays_reads_list_and_wrapper(tmp_path: Path) -> None:
    list_file = tmp_path / "list.json"
    list_file.write_text(json.dumps([_make_essay_dict(essay_id="e1")]), encoding="utf-8-sig")
    wrapped_file = tmp_path / "wrapped.json"
    wrapped_file.write_text(json.dumps({"essays": [_make_essay_dict()]}), encoding="utf-8")

    loaded_list = load_writing_essays(list_file)
    loaded_wrapped = load_writing_essays(wrapped_file)

    assert len(loaded_list) == 1
    assert loaded_list[0].essay_id == "e1"
    assert len(loaded_wrapped) == 1
    assert loaded_wrapped[0].human_band == 6.5


def test_load_writing_essays_rejects_invalid_inputs(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        load_writing_essays(tmp_path / "missing.json")

    bad_json = tmp_path / "bad.json"
    bad_json.write_text("{", encoding="utf-8")
    with pytest.raises(ValueError, match="not valid JSON"):
        load_writing_essays(bad_json)

    empty = tmp_path / "empty.json"
    empty.write_text("[]", encoding="utf-8")
    with pytest.raises(ValueError, match="at least one essay"):
        load_writing_essays(empty)

    bad_band = tmp_path / "band.json"
    bad_band.write_text(json.dumps([_make_essay_dict(human_band=6.3)]), encoding="utf-8")
    with pytest.raises(ValueError, match="not valid"):
        load_writing_essays(bad_band)

    missing_field = tmp_path / "missing_field.json"
    raw = _make_essay_dict()
    del raw["human_band"]
    missing_field.write_text(json.dumps([raw]), encoding="utf-8")
    with pytest.raises(ValueError, match="human_band"):
        load_writing_essays(missing_field)


def test_evaluate_writing_computes_mae_and_within_half_share() -> None:
    essays = [
        _make_essay(essay_id="e1", human_band=6.5),
        _make_essay(essay_id="e2", human_band=6.0),
        _make_essay(essay_id="e3", human_band=5.0),
    ]
    # Predicted bands: 6.5 (err 0.0), 6.5 (err 0.5 -> within 0.5), 6.5 (err 1.5 -> outside 0.5).
    llm = FakeRubricLLM(_band_reply(6.5), _band_reply(6.5), _band_reply(6.5))

    report = evaluate_writing(essays, llm, model_name="fake-claude")

    assert report.n == 3
    assert report.mae == pytest.approx((0.0 + 0.5 + 1.5) / 3)
    assert report.within_half_count == 2
    assert report.within_half_share == pytest.approx(2 / 3)
    assert report.is_meaningful is False

    md = report.format_markdown()
    assert "Warning:" in md
    assert f"fewer than {MIN_MEANINGFUL_ESSAYS}" in md
    assert "| Essays | Model | MAE | Within ±0.5 band |" in md
    assert "| 3 | `fake-claude` | 0.67 | 66.7% (2/3) |" in md


def test_evaluate_writing_with_ten_essays_has_no_warning() -> None:
    essays = [_make_essay(essay_id=f"e{i}", human_band=6.5) for i in range(10)]
    llm = FakeRubricLLM(*[_band_reply(6.5) for _ in range(10)])

    report = evaluate_writing(essays, llm, model_name="fake-claude")

    assert report.is_meaningful is True
    assert report.mae == 0.0
    assert report.within_half_share == 1.0
    assert "Warning:" not in report.format_markdown()


def test_evaluate_stability_computes_spread_and_markdown() -> None:
    llm = FakeRubricLLM(
        _band_reply(6.0),
        _band_reply(6.5),
        _band_reply(6.5),
        _band_reply(7.0),
        _band_reply(6.5),
    )

    report = evaluate_stability(
        "Should university education be free?",
        250,
        ESSAY,
        llm,
        model_name="fake-claude",
    )

    assert report.runs == 5
    assert report.bands == (6.0, 6.5, 6.5, 7.0, 6.5)
    assert report.min_band == 6.0
    assert report.max_band == 7.0
    assert report.mean_band == pytest.approx(6.5)
    assert report.stdev_band > 0.0

    md = report.format_markdown()
    assert "| Runs | Model | Min | Max | Mean | Std dev |" in md
    assert "| 5 | `fake-claude` | 6.0 | 7.0 | 6.50 |" in md


def test_evaluate_stability_single_run_and_validation() -> None:
    llm = FakeRubricLLM(_band_reply(6.0))
    single = evaluate_stability("Prompt?", 250, ESSAY, llm, runs=1, model_name="fake-claude")
    assert single.stdev_band == 0.0

    with pytest.raises(ValueError, match="runs"):
        evaluate_stability("Prompt?", 250, ESSAY, llm, runs=0, model_name="fake-claude")
