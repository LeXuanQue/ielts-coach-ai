"""Deterministic answer scoring (docs/SPEC.md §8). No LLM is ever involved here."""

import re
from typing import Literal

from pydantic import BaseModel

from ielts_coach.schemas import Question

ErrorType = Literal["wrong_answer", "not_given_confusion", "spelling", "word_limit_exceeded"]

_TRAILING_PUNCTUATION = ".,;:!?"

_TFNG_ALIASES = {
    "true": "true",
    "t": "true",
    "false": "false",
    "f": "false",
    "not given": "not given",
    "ng": "not given",
}

_NUMBER_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5}
_NUMBER_PATTERN = r"one|two|three|four|five|\d+"
# Matches "NO MORE THAN TWO WORDS" and "ONE WORD ONLY" (case-insensitive).
_WORD_LIMIT_PATTERNS = (
    re.compile(rf"no more than ({_NUMBER_PATTERN}) words?", re.IGNORECASE),
    re.compile(rf"({_NUMBER_PATTERN}) words? only", re.IGNORECASE),
)


class ScoreResult(BaseModel):
    """Outcome of scoring one answer. ``error_type`` is ``None`` when the answer is correct."""

    is_correct: bool
    correct_answer: str
    explanation: str
    error_type: ErrorType | None = None


def normalize(text: str) -> str:
    """Lowercase, collapse whitespace and strip trailing ``. , ; : ! ?``.

    Applied to both the learner's answer and the stored key so formatting never
    decides whether an answer is right.
    """
    cleaned = " ".join(text.lower().split())
    # Strip, re-trim, repeat: "yes . !" must lose the space between the marks too.
    while cleaned and cleaned[-1] in _TRAILING_PUNCTUATION:
        cleaned = cleaned.rstrip(_TRAILING_PUNCTUATION).rstrip()
    return cleaned


def levenshtein(a: str, b: str) -> int:
    """Edit distance (insert / delete / substitute) between two strings."""
    if len(a) < len(b):
        a, b = b, a
    previous = list(range(len(b) + 1))
    for i, char_a in enumerate(a, start=1):
        current = [i]
        for j, char_b in enumerate(b, start=1):
            cost = 0 if char_a == char_b else 1
            current.append(min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + cost))
        previous = current
    return previous[-1]


def parse_word_limit(question_text: str) -> int | None:
    """Return the word limit stated in a fill-blank question, or ``None`` if there is none."""
    for pattern in _WORD_LIMIT_PATTERNS:
        match = pattern.search(question_text)
        if match:
            raw = match.group(1).lower()
            return _NUMBER_WORDS.get(raw) or int(raw)
    return None


def _result(question: Question, error_type: ErrorType | None) -> ScoreResult:
    return ScoreResult(
        is_correct=error_type is None,
        correct_answer=question.correct_answer,
        explanation=question.explanation,
        error_type=error_type,
    )


def _score_true_false_notgiven(question: Question, user_answer: str) -> ErrorType | None:
    given = _TFNG_ALIASES.get(normalize(user_answer))
    key = _TFNG_ALIASES[normalize(question.correct_answer)]
    # Empty or unrecognised input is always a plain wrong answer, even if the key is NOT GIVEN.
    if given is None:
        return "wrong_answer"
    if given == key:
        return None
    if "not given" in (given, key):
        return "not_given_confusion"
    return "wrong_answer"


def _score_fill_blank(question: Question, user_answer: str) -> ErrorType | None:
    given = normalize(user_answer)
    if not given:
        return "wrong_answer"

    accepted = {normalize(question.correct_answer)}
    accepted.update(normalize(variant) for variant in question.accepted_variants)
    if given in accepted:
        return None

    limit = parse_word_limit(question.question_text)
    if limit is not None and len(given.split()) > limit:
        return "word_limit_exceeded"

    # IELTS penalises spelling, so a near-miss on a single word is marked wrong but labelled.
    if " " not in given and any(
        " " not in key and levenshtein(given, key) <= 1 for key in accepted
    ):
        return "spelling"
    return "wrong_answer"


def _score_matching_heading(question: Question, user_answer: str) -> ErrorType | None:
    return None if normalize(user_answer) == normalize(question.correct_answer) else "wrong_answer"


def score_answer(question: Question, user_answer: str) -> ScoreResult:
    """Score ``user_answer`` against ``question`` using the rules for its type."""
    if question.type == "true_false_notgiven":
        error_type = _score_true_false_notgiven(question, user_answer)
    elif question.type == "fill_blank":
        error_type = _score_fill_blank(question, user_answer)
    else:
        error_type = _score_matching_heading(question, user_answer)
    return _result(question, error_type)
