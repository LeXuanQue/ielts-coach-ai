"""Tests for LLM question generation. The LLM is always a fake: no network in tests."""

import json

import pytest

from ielts_coach.generation.question_gen import (
    GenerationError,
    LLMUpstreamError,
    generate_questions,
    parse_questions,
    strip_code_fences,
)
from ielts_coach.schemas import Passage, QuestionType

TFNG: list[QuestionType] = ["true_false_notgiven"]
EVIDENCE = "A green roof behaves more like a sponge."


class FakeLLM:
    """Returns queued replies in order and records every prompt it was given."""

    def __init__(self, *replies: str) -> None:
        self.replies = list(replies)
        self.prompts: list[str] = []

    def complete(self, prompt: str) -> str:
        self.prompts.append(prompt)
        return self.replies.pop(0)


def item(**overrides: object) -> dict[str, object]:
    base: dict[str, object] = {
        "type": "true_false_notgiven",
        "question_text": "Green roofs behave like sponges.",
        "options": [],
        "correct_answer": "TRUE",
        "accepted_variants": [],
        "explanation": "Paragraph C compares a green roof to a sponge.",
        "skill_tag": "detail",
        "evidence": EVIDENCE,
    }
    return {**base, **overrides}


def reply(*items: dict[str, object]) -> str:
    return json.dumps(list(items))


@pytest.fixture
def text(passages: dict[str, Passage]) -> str:
    return passages["p_001"].text


def test_strip_code_fences() -> None:
    assert strip_code_fences('```json\n[{"a": 1}]\n```') == '[{"a": 1}]'
    assert strip_code_fences("[1]") == "[1]"


def test_valid_reply_gets_generated_ids(text: str) -> None:
    llm = FakeLLM("```json\n" + reply(item(), item()) + "\n```")

    questions = generate_questions("p_001", text, 2, TFNG, llm)

    assert [q.question_id for q in questions] == ["p_001_q50", "p_001_q51"]
    assert questions[0].evidence == EVIDENCE
    assert len(llm.prompts) == 1


def test_not_given_question_needs_no_evidence(text: str) -> None:
    llm = FakeLLM(reply(item(correct_answer="NOT GIVEN", evidence=None)))

    questions = generate_questions("p_001", text, 1, TFNG, llm)

    assert questions[0].evidence is None


def test_evidence_matching_ignores_line_breaks(text: str) -> None:
    llm = FakeLLM(reply(item(evidence="A green roof\nbehaves  more like a sponge.")))

    assert generate_questions("p_001", text, 1, TFNG, llm)


def test_hallucinated_evidence_is_rejected(text: str) -> None:
    fake = item(evidence="Green roofs were invented in Norway in 1850.")
    llm = FakeLLM(reply(fake), reply(fake))

    with pytest.raises(GenerationError, match="not found verbatim"):
        generate_questions("p_001", text, 1, TFNG, llm)


def test_retry_appends_the_validation_error(text: str) -> None:
    llm = FakeLLM("not json at all", reply(item()))

    questions = generate_questions("p_001", text, 1, TFNG, llm)

    assert len(questions) == 1
    assert len(llm.prompts) == 2
    assert "not valid JSON" in llm.prompts[1]
    assert "not valid JSON" not in llm.prompts[0]


@pytest.mark.parametrize(
    ("bad_reply", "message"),
    [
        ("not json", "not valid JSON"),
        ('{"a": 1}', "JSON list"),
        (reply(), "Expected 1 questions but got 0"),
        ('["text"]', "not a JSON object"),
        (reply(item(evidence=None)), "needs an evidence sentence"),
        (reply(item(correct_answer="MAYBE")), "is invalid"),
        (reply(item(type="fill_blank")), "not in"),
        (reply(item(correct_answer="NOT GIVEN")), "evidence must be null"),
    ],
)
def test_parse_questions_rejects_bad_replies(bad_reply: str, message: str, text: str) -> None:
    with pytest.raises(ValueError, match=message):
        parse_questions(bad_reply, "p_001", text, 1, TFNG)


def test_extra_questions_are_trimmed_to_n(text: str) -> None:
    questions = parse_questions(reply(item(), item(), item()), "p_001", text, 2, TFNG)

    assert len(questions) == 2


def test_two_failures_raise_generation_error(text: str) -> None:
    llm = FakeLLM("nope", "still nope")

    with pytest.raises(GenerationError, match="not valid JSON"):
        generate_questions("p_001", text, 1, TFNG, llm)
    assert len(llm.prompts) == 2


def test_v2_prompt_supports_multiple_choice(text: str) -> None:
    mc = item(
        type="multiple_choice",
        question_text="What does a green roof behave like?",
        options=["A. A mirror", "B. A sponge", "C. A drain"],
        correct_answer="B",
    )
    llm = FakeLLM(reply(mc, mc))

    questions = generate_questions("p_001", text, 2, ["multiple_choice"], llm)

    assert "multiple_choice" in llm.prompts[0]
    assert "A. Option A" in llm.prompts[0]
    assert [q.question_id for q in questions] == ["p_001_q50", "p_001_q51"]
    assert questions[0].type == "multiple_choice"


def test_upstream_error_propagates_without_retry(text: str) -> None:
    class FailingLLM:
        def __init__(self) -> None:
            self.prompts: list[str] = []

        def complete(self, prompt: str) -> str:
            self.prompts.append(prompt)
            raise LLMUpstreamError("rate limited")

    llm = FailingLLM()
    with pytest.raises(LLMUpstreamError, match="rate limited"):
        generate_questions("p_001", text, 1, TFNG, llm)
    assert len(llm.prompts) == 1
