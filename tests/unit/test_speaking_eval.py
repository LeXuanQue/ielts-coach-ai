"""Unit tests for Speaking grader accuracy and stability evaluation."""

import json
from pathlib import Path

import pytest

from ielts_coach.evaluation.speaking import (
    SpeakingEvalSample,
    evaluate_speaking,
    evaluate_speaking_stability,
    load_speaking_samples,
)
from ielts_coach.evaluation.writing import MIN_MEANINGFUL_ESSAYS, MultiStabilityReport
from tests.fakes import SPOKEN, speaking_reply
from tests.unit.test_writing_grader import FakeRubricLLM


def _make_sample_dict(**overrides: object) -> dict[str, object]:
    base: dict[str, object] = {
        "part": 1,
        "prompt_text": "Tell me about the food in your hometown.",
        "transcript": SPOKEN,
        "duration_seconds": 12.0,
        "human_band": 6.0,
    }
    return {**base, **overrides}


def _make_sample(**overrides: object) -> SpeakingEvalSample:
    return SpeakingEvalSample.model_validate(_make_sample_dict(**overrides))


def _band_reply(band: float) -> str:
    feedback = {"band": band, "comment": "Clear answer.", "quotes": ["love the food"]}
    return speaking_reply(
        criteria={
            "fluency_coherence": feedback,
            "lexical_resource": feedback,
            "grammatical_range_accuracy": feedback,
        }
    )


def test_load_speaking_samples_reads_list_and_wrapper(tmp_path: Path) -> None:
    list_file = tmp_path / "list.json"
    list_file.write_text(json.dumps([_make_sample_dict(sample_id="s1")]), encoding="utf-8-sig")
    wrapped_file = tmp_path / "wrapped.json"
    wrapped_file.write_text(
        json.dumps({"samples": [_make_sample_dict(part=2, human_band=6.5)]}), encoding="utf-8"
    )

    loaded_list = load_speaking_samples(list_file)
    loaded_wrapped = load_speaking_samples(wrapped_file)

    assert len(loaded_list) == 1
    assert loaded_list[0].sample_id == "s1"
    assert loaded_list[0].part == 1
    assert len(loaded_wrapped) == 1
    assert loaded_wrapped[0].part == 2
    assert loaded_wrapped[0].human_band == 6.5


def test_load_speaking_samples_rejects_invalid_inputs(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        load_speaking_samples(tmp_path / "missing.json")

    empty = tmp_path / "empty.json"
    empty.write_text("[]", encoding="utf-8")
    with pytest.raises(ValueError, match="at least one sample"):
        load_speaking_samples(empty)

    bad_part = tmp_path / "part.json"
    bad_part.write_text(json.dumps([_make_sample_dict(part=3)]), encoding="utf-8")
    with pytest.raises(ValueError, match="not valid"):
        load_speaking_samples(bad_part)


def test_evaluate_speaking_computes_metrics_bias_and_retries() -> None:
    samples = [
        _make_sample(sample_id="s1", human_band=5.0),
        _make_sample(sample_id="s2", human_band=6.5),
        _make_sample(sample_id="s3", human_band=7.5),
    ]
    # s1: bad JSON once -> 1 retry -> 6.0 (+1.0 err); s2: 6.5 (0.0); s3: 6.5 (-1.0).
    llm = FakeRubricLLM(
        "{not json",
        _band_reply(6.0),
        _band_reply(6.5),
        _band_reply(6.5),
    )

    report = evaluate_speaking(samples, llm, model_name="fake-model")

    assert report.n == 3
    assert report.mae == pytest.approx((1.0 + 0.0 + 1.0) / 3)
    assert report.mean_signed_error == pytest.approx(0.0)
    assert report.within_half_count == 1
    assert report.is_meaningful is False
    assert [o.retries for o in report.outcomes] == [1, 0, 0]

    md = report.format_markdown()
    assert "Warning:" in md
    assert f"fewer than {MIN_MEANINGFUL_ESSAYS} samples" in md
    assert "essays" not in md
    assert "| Samples | Model | MAE | Mean signed error | Within ±0.5 band |" in md

    audit = report.format_audit_markdown()
    assert "Retries: 1 across 1/3 item(s)" in audit
    assert "`s1`" in audit
    assert "`s2`" in audit
    assert "`s3`" in audit
    assert "Low (<= 5.5)" in audit
    assert "Mid (6.0-6.5)" in audit
    assert "High (>= 7.0)" in audit


def test_evaluate_speaking_stability_and_multi_report() -> None:
    sample = _make_sample(sample_id="s1", human_band=6.0)
    llm = FakeRubricLLM(_band_reply(6.0), _band_reply(6.5), _band_reply(7.0))

    rep = evaluate_speaking_stability(sample, llm, runs=3, model_name="fake-model")

    assert rep.runs == 3
    assert rep.bands == (6.0, 6.5, 7.0)
    assert rep.essay_id == "s1"
    multi = MultiStabilityReport(model_name="fake-model", runs=3, reports=(rep,))
    assert "| `s1` |" in multi.format_markdown()
