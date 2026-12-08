"""Tests for the SPEC v2 data contracts (docs/SPEC.md §6.1 licence fields, §6.3-§6.7)."""

from datetime import date
from typing import Any

import pytest
from pydantic import ValidationError

from ielts_coach.schemas import (
    ALLOWED_LICENSES,
    CriterionFeedback,
    ListeningItem,
    Passage,
    Question,
    SpeakingFeedback,
    SpeakingPrompt,
    WritingFeedback,
    WritingPrompt,
)

SHA = "a" * 64
TRANSCRIPT = "Welcome to the city museum. The tour starts at nine o'clock."


def passage(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "passage_id": "p_100",
        "title": "Bees",
        "topic": "science",
        "difficulty": "band_6_7",
        "source": "Wikipedia",
        "license": "CC-BY-SA-4.0",
        "source_url": "https://en.wikipedia.org/wiki/Bee",
        "retrieved_at": "2026-11-20",
        "attribution": "Wikipedia contributors",
        "text": "Bees collect pollen.",
    }
    return {**base, **overrides}


def mc_question(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "question_id": "l_001_q01",
        "type": "multiple_choice",
        "question_text": "When does the tour start?",
        "options": ["A. At eight", "B. At nine", "C. At ten"],
        "correct_answer": "B",
        "explanation": "The guide says nine o'clock.",
        "skill_tag": "detail",
        "evidence": "The tour starts at nine o'clock.",
    }
    return {**base, **overrides}


def listening(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "listening_id": "l_001",
        "title": "Museum tour",
        "topic": "history",
        "difficulty": "band_5_6",
        "source": "Recorded by the team",
        "license": "original",
        "audio_file": "l_001.mp3",
        "audio_sha256": SHA,
        "duration_seconds": 215,
        "transcript": TRANSCRIPT,
        "questions": [mc_question()],
    }
    return {**base, **overrides}


def criterion(band: float = 6.5, quotes: tuple[str, ...] = ()) -> dict[str, Any]:
    return {"band": band, "comment": "Clear position.", "quotes": list(quotes)}


def writing_feedback(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "submission_id": 1,
        "word_count": 263,
        "under_length": False,
        "criteria": {
            "task_response": criterion(),
            "coherence_cohesion": criterion(6.0),
            "lexical_resource": criterion(),
            "grammatical_range_accuracy": criterion(6.0),
        },
        "overall_band": 6.5,
        "strengths": ["Clear position"],
        "improvements": ["Vary linking words"],
        "rubric_version": "WRITING_RUBRIC_V1",
        "model": "claude-sonnet-5",
    }
    return {**base, **overrides}


# --- licences (§6.1) --------------------------------------------------------


def test_allowed_licenses_match_spec() -> None:
    assert {
        "original",
        "public-domain",
        "CC0-1.0",
        "CC-BY-4.0",
        "CC-BY-2.5",
        "CC-BY-SA-4.0",
    } == ALLOWED_LICENSES


def test_crawled_passage_with_full_licence_fields_parses() -> None:
    parsed = Passage.model_validate(passage())

    assert parsed.license == "CC-BY-SA-4.0"
    assert parsed.retrieved_at == date(2026, 11, 20)


def test_original_passage_needs_no_url_or_attribution() -> None:
    parsed = Passage.model_validate(
        passage(license="original", source_url=None, retrieved_at=None, attribution=None)
    )

    assert parsed.source_url is None


@pytest.mark.parametrize("license_", ["CC-BY-NC-4.0", "CC-BY-ND-4.0", "all-rights-reserved", None])
def test_licence_must_be_on_allow_list(license_: str | None) -> None:
    with pytest.raises(ValidationError):
        Passage.model_validate(passage(license=license_))


def test_licence_is_required() -> None:
    data = passage()
    del data["license"]

    with pytest.raises(ValidationError):
        Passage.model_validate(data)


@pytest.mark.parametrize("missing", ["source_url", "retrieved_at"])
def test_non_original_content_needs_url_and_date(missing: str) -> None:
    with pytest.raises(ValidationError, match=missing):
        Passage.model_validate(passage(**{missing: None}))


@pytest.mark.parametrize("license_", ["CC-BY-4.0", "CC-BY-2.5", "CC-BY-SA-4.0"])
def test_cc_by_needs_attribution(license_: str) -> None:
    with pytest.raises(ValidationError, match="attribution"):
        Passage.model_validate(passage(license=license_, attribution=None))


@pytest.mark.parametrize("license_", ["public-domain", "CC0-1.0"])
def test_public_domain_needs_no_attribution(license_: str) -> None:
    assert Passage.model_validate(passage(license=license_, attribution=None)).attribution is None


# --- multiple_choice (§6.1, §8) ----------------------------------------------


def test_multiple_choice_answer_is_an_option_label() -> None:
    assert Question.model_validate(mc_question()).correct_answer == "B"


def test_multiple_choice_rejects_answer_that_is_not_a_label() -> None:
    with pytest.raises(ValidationError, match="not one of the option labels"):
        Question.model_validate(mc_question(correct_answer="D"))


def test_multiple_choice_needs_options() -> None:
    with pytest.raises(ValidationError, match="multiple_choice questions need options"):
        Question.model_validate(mc_question(options=[]))


# --- Listening item (§6.3) ---------------------------------------------------


def test_valid_listening_item_parses() -> None:
    item = ListeningItem.model_validate(listening())

    assert item.questions[0].type == "multiple_choice"
    assert item.duration_seconds == 215


def test_listening_question_ids_must_start_with_item_id() -> None:
    data = listening(questions=[mc_question(question_id="l_002_q01")])

    with pytest.raises(ValidationError, match="must start with 'l_001_q'"):
        ListeningItem.model_validate(data)


def test_listening_evidence_must_be_in_transcript() -> None:
    data = listening(questions=[mc_question(evidence="The tour is free.")])

    with pytest.raises(ValidationError, match="not found verbatim"):
        ListeningItem.model_validate(data)


def test_listening_questions_need_evidence() -> None:
    with pytest.raises(ValidationError, match="needs evidence"):
        ListeningItem.model_validate(listening(questions=[mc_question(evidence=None)]))


def test_listening_rejects_reading_only_question_types() -> None:
    tfng = mc_question(
        type="true_false_notgiven", options=[], correct_answer="TRUE", question_text="It is free."
    )

    with pytest.raises(ValidationError, match="fill_blank or multiple_choice"):
        ListeningItem.model_validate(listening(questions=[tfng]))


@pytest.mark.parametrize(
    "audio_file", ["../secret.mp3", "audio/l_001.mp3", "..\\l_001.mp3", "l_001", ""]
)
def test_audio_file_must_be_a_plain_file_name(audio_file: str) -> None:
    with pytest.raises(ValidationError):
        ListeningItem.model_validate(listening(audio_file=audio_file))


@pytest.mark.parametrize("sha", ["abc", "G" * 64, "A" * 64])
def test_audio_sha256_must_be_lowercase_hex(sha: str) -> None:
    with pytest.raises(ValidationError):
        ListeningItem.model_validate(listening(audio_sha256=sha))


def test_listening_duration_must_be_positive() -> None:
    with pytest.raises(ValidationError):
        ListeningItem.model_validate(listening(duration_seconds=0))


# --- Writing / Speaking prompts (§6.4, §6.5) ---------------------------------


def writing_prompt(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "prompt_id": "w_001",
        "task": "task_2",
        "topic": "education",
        "prompt_text": "Some people think university should be free. Discuss.",
        "min_words": 250,
        "time_limit_minutes": 40,
        "source": "Written by the team",
        "license": "original",
    }
    return {**base, **overrides}


def speaking_prompt(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "prompt_id": "s_002",
        "part": 2,
        "topic": "hometown",
        "prompt_text": "Describe a place you like to visit.",
        "cue_points": ["where it is", "why you like it"],
        "prep_seconds": 60,
        "max_speak_seconds": 120,
        "source": "Written by the team",
        "license": "original",
    }
    return {**base, **overrides}


def test_valid_writing_prompt_parses() -> None:
    assert WritingPrompt.model_validate(writing_prompt()).min_words == 250


@pytest.mark.parametrize(
    "override",
    [{"task": "task_1"}, {"license": "CC-BY-4.0"}, {"min_words": 0}, {"topic": "sports"}],
)
def test_writing_prompt_rejects_bad_fields(override: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        WritingPrompt.model_validate(writing_prompt(**override))


def test_valid_speaking_part_1_and_2_parse() -> None:
    part1 = speaking_prompt(part=1, cue_points=[], prep_seconds=0, max_speak_seconds=45)

    assert SpeakingPrompt.model_validate(part1).part == 1
    assert SpeakingPrompt.model_validate(speaking_prompt()).cue_points[0] == "where it is"


def test_speaking_part_3_is_not_in_v2() -> None:
    with pytest.raises(ValidationError):
        SpeakingPrompt.model_validate(speaking_prompt(part=3))


def test_speaking_part_2_needs_cue_points_and_part_1_has_none() -> None:
    with pytest.raises(ValidationError, match="cue_points"):
        SpeakingPrompt.model_validate(speaking_prompt(cue_points=[]))
    with pytest.raises(ValidationError, match="cue_points"):
        SpeakingPrompt.model_validate(speaking_prompt(part=1))


# --- Feedback (§6.6, §6.7, §14.1) ---------------------------------------------


@pytest.mark.parametrize("band", [0, 0.5, 4, 6.5, 9])
def test_band_accepts_half_steps_between_0_and_9(band: float) -> None:
    assert CriterionFeedback.model_validate(criterion(band)).band == band


@pytest.mark.parametrize("band", [-0.5, 9.5, 6.25, 6.7, 10])
def test_band_rejects_out_of_range_or_off_step(band: float) -> None:
    with pytest.raises(ValidationError, match="band"):
        CriterionFeedback.model_validate(criterion(band))


def test_writing_feedback_is_always_an_estimate() -> None:
    feedback = WritingFeedback.model_validate(writing_feedback())

    assert feedback.is_estimate is True
    with pytest.raises(ValidationError):
        WritingFeedback.model_validate(writing_feedback(is_estimate=False))


def test_writing_feedback_needs_all_four_criteria() -> None:
    data = writing_feedback()
    del data["criteria"]["lexical_resource"]

    with pytest.raises(ValidationError, match="lexical_resource"):
        WritingFeedback.model_validate(data)


@pytest.mark.parametrize("strengths", [[], ["a", "b", "c", "d"]])
def test_writing_feedback_has_one_to_three_strengths(strengths: list[str]) -> None:
    with pytest.raises(ValidationError):
        WritingFeedback.model_validate(writing_feedback(strengths=strengths))


def speaking_feedback(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "attempt_id": 7,
        "transcript": "I live in Hanoi.",
        "metrics": {
            "duration_seconds": 61.4,
            "word_count": 132,
            "words_per_minute": 129.0,
            "pause_count": 6,
            "longest_pause_seconds": 1.8,
            "filler_count": 2,
            "filler_ratio": 0.015,
            "type_token_ratio": 0.58,
        },
        "criteria": {
            "fluency_coherence": criterion(6.0),
            "lexical_resource": criterion(6.0),
            "grammatical_range_accuracy": criterion(6.0),
        },
        "overall_band": 6.0,
        "asr_model": "small.en",
        "rubric_version": "SPEAKING_RUBRIC_V1",
    }
    return {**base, **overrides}


def test_speaking_feedback_is_partial_estimate_without_pronunciation() -> None:
    feedback = SpeakingFeedback.model_validate(speaking_feedback())

    assert feedback.pronunciation is None
    assert feedback.is_partial is True
    assert feedback.is_estimate is True


@pytest.mark.parametrize(
    "override", [{"pronunciation": 6.0}, {"is_partial": False}, {"is_estimate": False}]
)
def test_speaking_feedback_cannot_claim_pronunciation_or_certainty(
    override: dict[str, Any],
) -> None:
    with pytest.raises(ValidationError):
        SpeakingFeedback.model_validate(speaking_feedback(**override))


def test_speaking_ratios_are_between_0_and_1() -> None:
    data = speaking_feedback()
    data["metrics"]["filler_ratio"] = 1.5

    with pytest.raises(ValidationError):
        SpeakingFeedback.model_validate(data)
