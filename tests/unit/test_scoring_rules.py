"""Table-driven tests for rule-based scoring (docs/SPEC.md §8)."""

import pytest

from ielts_coach.schemas import Question
from ielts_coach.scoring.rules import (
    ErrorType,
    levenshtein,
    normalize,
    parse_word_limit,
    score_answer,
)


def _tfng(answer: str) -> Question:
    return Question(
        question_id="p_x_q01",
        type="true_false_notgiven",
        question_text="Statement.",
        correct_answer=answer,
        explanation="Because.",
        skill_tag="detail",
    )


def _fill(answer: str, text: str = "Fill ______. Write ONE WORD ONLY.", variants=()) -> Question:
    return Question(
        question_id="p_x_q02",
        type="fill_blank",
        question_text=text,
        correct_answer=answer,
        accepted_variants=tuple(variants),
        explanation="Because.",
        skill_tag="vocabulary",
    )


_HEADING = Question(
    question_id="p_x_q03",
    type="matching_heading",
    question_text="Choose the heading.",
    options=("i. First", "ii. Second", "iii. Third"),
    correct_answer="ii",
    explanation="Because.",
    skill_tag="main_idea",
)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("  True  ", "true"),
        ("NOT   GIVEN", "not given"),
        ("sedum.", "sedum"),
        ("sedum . !", "sedum"),
        ("a,b;", "a,b"),
        ("", ""),
        ("?!.", ""),
        ("two\twords\n", "two words"),
    ],
)
def test_normalize(raw: str, expected: str) -> None:
    assert normalize(raw) == expected


@pytest.mark.parametrize(
    ("a", "b", "distance"),
    [
        ("", "", 0),
        ("abc", "abc", 0),
        ("abc", "abd", 1),
        ("abc", "ab", 1),
        ("ab", "abc", 1),
        ("kitten", "sitting", 3),
        ("", "abc", 3),
    ],
)
def test_levenshtein(a: str, b: str, distance: int) -> None:
    assert levenshtein(a, b) == distance


@pytest.mark.parametrize(
    ("text", "limit"),
    [
        ("Write NO MORE THAN TWO WORDS.", 2),
        ("write no more than 3 words", 3),
        ("Write ONE WORD ONLY.", 1),
        ("no more than one word", 1),
        ("Complete the sentence.", None),
    ],
)
def test_parse_word_limit(text: str, limit: int | None) -> None:
    assert parse_word_limit(text) == limit


@pytest.mark.parametrize(
    ("key", "answer", "correct", "error"),
    [
        ("TRUE", "true", True, None),
        ("TRUE", "T", True, None),
        ("TRUE", " True. ", True, None),
        ("FALSE", "f", True, None),
        ("NOT GIVEN", "ng", True, None),
        ("NOT GIVEN", "Not  Given", True, None),
        ("TRUE", "FALSE", False, "wrong_answer"),
        ("FALSE", "true", False, "wrong_answer"),
        ("TRUE", "NOT GIVEN", False, "not_given_confusion"),
        ("FALSE", "ng", False, "not_given_confusion"),
        ("NOT GIVEN", "true", False, "not_given_confusion"),
        ("NOT GIVEN", "F", False, "not_given_confusion"),
        ("TRUE", "", False, "wrong_answer"),
        ("TRUE", "maybe", False, "wrong_answer"),
        ("NOT GIVEN", "", False, "wrong_answer"),
        ("NOT GIVEN", "maybe", False, "wrong_answer"),
    ],
)
def test_true_false_notgiven(key: str, answer: str, correct: bool, error: ErrorType | None) -> None:
    result = score_answer(_tfng(key), answer)

    assert result.is_correct is correct
    assert result.error_type == error


@pytest.mark.parametrize(
    ("question", "answer", "correct", "error"),
    [
        (_fill("sedum"), "sedum", True, None),
        (_fill("sedum"), "  SEDUM. ", True, None),
        (_fill("sedum", variants=["stonecrop"]), "Stonecrop", True, None),
        (_fill("sedum"), "sedun", False, "spelling"),  # substitution
        (_fill("sedum"), "sedu", False, "spelling"),  # deletion
        (_fill("sedum"), "seddum", False, "spelling"),  # insertion
        (_fill("sedum"), "sedxx", False, "wrong_answer"),  # distance 2
        (_fill("sedum"), "moss", False, "wrong_answer"),
        (_fill("sedum"), "", False, "wrong_answer"),
        (_fill("sedum"), "  . ", False, "wrong_answer"),
        (_fill("sedum"), "sedum plant", False, "word_limit_exceeded"),
        (_fill("sedum"), "sedun plant", False, "word_limit_exceeded"),
        # key with a space: near-miss is not treated as a single-word spelling error
        (
            _fill("solar power", "Fill ______. NO MORE THAN TWO WORDS."),
            "solar powr",
            False,
            "wrong_answer",
        ),
        (_fill("solar power", "Fill ______. NO MORE THAN TWO WORDS."), "solar power", True, None),
        (
            _fill("solar power", "Fill ______. NO MORE THAN TWO WORDS."),
            "the solar power",
            False,
            "word_limit_exceeded",
        ),
        # multi-word key with a single-word answer
        (
            _fill("solar power", "Fill ______. NO MORE THAN TWO WORDS."),
            "solar",
            False,
            "wrong_answer",
        ),
        # a multi-word key mixed with single-word variant: only the single word counts for spelling
        (
            _fill("solar power", "Fill ______. NO MORE THAN TWO WORDS.", ["sun"]),
            "sin",
            False,
            "spelling",
        ),
        # no stated limit: long answers are simply wrong
        (_fill("sedum", "Fill ______."), "sedum plant", False, "wrong_answer"),
    ],
)
def test_fill_blank(
    question: Question, answer: str, correct: bool, error: ErrorType | None
) -> None:
    result = score_answer(question, answer)

    assert result.is_correct is correct
    assert result.error_type == error


@pytest.mark.parametrize(
    ("answer", "correct", "error"),
    [
        ("ii", True, None),
        ("II", True, None),
        (" ii. ", True, None),
        ("iii", False, "wrong_answer"),
        ("", False, "wrong_answer"),
        ("two", False, "wrong_answer"),
    ],
)
def test_matching_heading(answer: str, correct: bool, error: ErrorType | None) -> None:
    result = score_answer(_HEADING, answer)

    assert result.is_correct is correct
    assert result.error_type == error


def test_result_carries_key_and_explanation() -> None:
    result = score_answer(_tfng("FALSE"), "true")

    assert result.correct_answer == "FALSE"
    assert result.explanation == "Because."
