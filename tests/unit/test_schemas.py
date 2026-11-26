"""Tests for the Pydantic data contracts in docs/SPEC.md §6 (passages, questions, vocab)."""

from typing import Any

import pytest
from pydantic import ValidationError

from ielts_coach.schemas import Chunk, Passage, Question, RetrievedChunk, VocabEntry


def make_question(**overrides: Any) -> dict[str, Any]:
    """A valid TRUE/FALSE/NOT GIVEN question; override any field per test."""
    base: dict[str, Any] = {
        "question_id": "p_001_q01",
        "type": "true_false_notgiven",
        "question_text": "Green roofs keep buildings cooler.",
        "options": [],
        "correct_answer": "TRUE",
        "accepted_variants": [],
        "explanation": "Paragraph B says the soil acts as insulation.",
        "skill_tag": "detail",
        "evidence": "The soil acts as insulation.",
    }
    return {**base, **overrides}


def make_passage(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "passage_id": "p_001",
        "title": "Gardens Above the Streets",
        "topic": "environment",
        "difficulty": "band_6_7",
        "source": "Original text written for tests.",
        "license": "original",
        "text": "Roofs are hot.\n\nThe soil acts as insulation.",
        "questions": [make_question()],
    }
    return {**base, **overrides}


def make_vocab(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "vocab_id": "v_001",
        "headword": "insulation",
        "part_of_speech": "noun",
        "definition": "Material that stops heat from escaping.",
        "collocations": ["thermal insulation"],
        "example": "The soil acts as insulation.",
        "topic": "environment",
        "band_level": "band_6_7",
    }
    return {**base, **overrides}


def error_locs(exc: ValidationError) -> list[tuple[int | str, ...]]:
    return [tuple(err["loc"]) for err in exc.errors()]


# --- Passage ---------------------------------------------------------------


def test_valid_passage_parses() -> None:
    passage = Passage.model_validate(make_passage())

    assert passage.passage_id == "p_001"
    assert passage.questions[0].type == "true_false_notgiven"


def test_passage_rejects_unknown_topic() -> None:
    with pytest.raises(ValidationError) as exc_info:
        Passage.model_validate(make_passage(topic="sports"))

    assert ("topic",) in error_locs(exc_info.value)


@pytest.mark.parametrize("source", [None, "", "   "])
def test_passage_requires_non_blank_source(source: str | None) -> None:
    data = make_passage(source=source)

    with pytest.raises(ValidationError) as exc_info:
        Passage.model_validate(data)

    assert ("source",) in error_locs(exc_info.value)


def test_passage_rejects_unknown_fields() -> None:
    # Catches typos such as "questoins" that would otherwise be silently ignored.
    with pytest.raises(ValidationError) as exc_info:
        Passage.model_validate(make_passage(questoins=[]))

    assert ("questoins",) in error_locs(exc_info.value)


def test_question_id_must_start_with_passage_id() -> None:
    data = make_passage(questions=[make_question(question_id="p_999_q01")])

    with pytest.raises(ValidationError) as exc_info:
        Passage.model_validate(data)

    assert ("questions",) in error_locs(exc_info.value)
    assert "p_999_q01" in str(exc_info.value)


def test_question_ids_must_be_unique_within_passage() -> None:
    data = make_passage(questions=[make_question(), make_question()])

    with pytest.raises(ValidationError, match="duplicate question_id"):
        Passage.model_validate(data)


def test_evidence_must_appear_verbatim_in_text() -> None:
    data = make_passage(questions=[make_question(evidence="Roofs are made of gold.")])

    with pytest.raises(ValidationError, match="evidence not found"):
        Passage.model_validate(data)


def test_evidence_match_ignores_whitespace_differences() -> None:
    data = make_passage(text="Roofs are hot.\n\nThe soil\n acts   as insulation.")

    passage = Passage.model_validate(data)

    assert passage.questions[0].evidence == "The soil acts as insulation."


def test_passage_is_immutable() -> None:
    passage = Passage.model_validate(make_passage())

    with pytest.raises(ValidationError):
        passage.title = "changed"  # type: ignore[misc]


# --- Question --------------------------------------------------------------


@pytest.mark.parametrize("answer", ["TRUE", "false", "Not Given"])
def test_tfng_accepts_canonical_answers(answer: str) -> None:
    evidence = None if answer.lower() == "not given" else "x"

    question = Question.model_validate(make_question(correct_answer=answer, evidence=evidence))

    assert question.correct_answer == answer


def test_tfng_rejects_non_canonical_answer() -> None:
    with pytest.raises(ValidationError, match="TRUE, FALSE or NOT GIVEN"):
        Question.model_validate(make_question(correct_answer="yes"))


def test_not_given_answer_must_have_null_evidence() -> None:
    with pytest.raises(ValidationError, match="evidence must be null"):
        Question.model_validate(make_question(correct_answer="NOT GIVEN", evidence="something"))


def test_matching_heading_requires_options() -> None:
    data = make_question(type="matching_heading", correct_answer="ii", options=[])

    with pytest.raises(ValidationError, match="options"):
        Question.model_validate(data)


def test_matching_heading_answer_must_be_an_option_label() -> None:
    data = make_question(
        type="matching_heading",
        options=["i. First heading", "ii. Second heading"],
        correct_answer="iv",
    )

    with pytest.raises(ValidationError, match="not one of the option labels"):
        Question.model_validate(data)


def test_matching_heading_label_match_is_case_insensitive() -> None:
    data = make_question(
        type="matching_heading",
        options=["i. First heading", "ii. Second heading"],
        correct_answer="II",
    )

    question = Question.model_validate(data)

    assert question.correct_answer == "II"


def test_unknown_skill_tag_rejected() -> None:
    with pytest.raises(ValidationError) as exc_info:
        Question.model_validate(make_question(skill_tag="grammar"))

    assert ("skill_tag",) in error_locs(exc_info.value)


def test_evidence_is_optional() -> None:
    data = make_question()
    data.pop("evidence")

    question = Question.model_validate(data)

    assert question.evidence is None


# --- VocabEntry ------------------------------------------------------------


def test_valid_vocab_parses() -> None:
    entry = VocabEntry.model_validate(make_vocab())

    assert entry.headword == "insulation"
    assert entry.collocations == ("thermal insulation",)


def test_vocab_rejects_unknown_band_level() -> None:
    with pytest.raises(ValidationError) as exc_info:
        VocabEntry.model_validate(make_vocab(band_level="band_9"))

    assert ("band_level",) in error_locs(exc_info.value)


def test_vocab_requires_headword() -> None:
    with pytest.raises(ValidationError) as exc_info:
        VocabEntry.model_validate(make_vocab(headword=" "))

    assert ("headword",) in error_locs(exc_info.value)


# --- Chunk / RetrievedChunk ------------------------------------------------


def test_chunk_id_combines_passage_and_index() -> None:
    chunk = Chunk(passage_id="p_001", chunk_index=7, text="Roofs are hot.", word_count=3)

    assert chunk.chunk_id == "p_001__c007"


def test_chunk_word_count_must_match_text() -> None:
    with pytest.raises(ValidationError, match="word_count"):
        Chunk(passage_id="p_001", chunk_index=0, text="Roofs are hot.", word_count=5)


def test_chunk_index_cannot_be_negative() -> None:
    with pytest.raises(ValidationError) as exc_info:
        Chunk(passage_id="p_001", chunk_index=-1, text="Roofs are hot.", word_count=3)

    assert ("chunk_index",) in error_locs(exc_info.value)


def test_retrieved_chunk_exposes_chunk_id() -> None:
    result = RetrievedChunk(
        passage_id="p_002",
        chunk_index=1,
        text="Batteries are cheaper.",
        score=0.42,
        topic="technology",
        difficulty="band_5_6",
        title="The New Electric Bicycle",
    )

    assert result.chunk_id == "p_002__c001"
