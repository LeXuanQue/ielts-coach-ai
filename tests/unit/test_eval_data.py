"""The committed retrieval query set must be well formed and must not leak its own answers."""

import re
from collections import Counter
from pathlib import Path

import pytest

from ielts_coach.evaluation.retrieval import QuerySet, load_query_set
from ielts_coach.schemas import Passage
from ielts_coach.validation import load_passages

ROOT = Path(__file__).resolve().parents[2]
QUERIES_FILE = ROOT / "data" / "eval" / "retrieval_queries.json"
PASSAGES_DIR = ROOT / "data" / "raw" / "passages"

QUERY_COUNT = 32
# "confusable" queries are answered by one passage but share their topic or vocabulary with
# another (batteries in e-bikes vs e-waste, mining in vents vs e-waste, learning in sleep vs
# flipped classrooms, ...), so a ranker has to tell near neighbours apart.
KIND_COUNTS = {"direct": 8, "paraphrase": 8, "detail": 4, "confusable": 12}
MIN_QUERIES_PER_PASSAGE = 2
# A query that shares this many words in a row with its passage is a copy, not a question.
MAX_SHARED_RUN = 4
LONGEST_RUN_CHECKED = 12


@pytest.fixture(scope="module")
def query_set() -> QuerySet:
    return load_query_set(QUERIES_FILE)


@pytest.fixture(scope="module")
def passages() -> dict[str, Passage]:
    report = load_passages(PASSAGES_DIR)
    assert report.is_ok, report.format()
    return {passage.passage_id: passage for passage in report.valid}


def words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def longest_shared_run(query: str, text: str) -> int:
    """Length of the longest run of consecutive words that appears in both texts."""
    query_words, text_words = words(query), words(text)
    text_runs = {
        tuple(text_words[i : i + n])
        for n in range(1, LONGEST_RUN_CHECKED)
        for i in range(len(text_words))
    }
    longest = 0
    for start in range(len(query_words)):
        for length in range(1, len(query_words) - start + 1):
            if tuple(query_words[start : start + length]) in text_runs:
                longest = max(longest, length)
    return longest


def test_the_query_set_has_the_expected_size(query_set: QuerySet) -> None:
    assert len(query_set.queries) == QUERY_COUNT


def test_kinds_are_balanced(query_set: QuerySet) -> None:
    assert dict(Counter(query.kind for query in query_set.queries)) == KIND_COUNTS


def test_every_expected_passage_exists(query_set: QuerySet, passages: dict[str, Passage]) -> None:
    unknown = {q.expected_passage_id for q in query_set.queries} - set(passages)
    assert not unknown


def test_every_passage_is_asked_about_at_least_twice(
    query_set: QuerySet, passages: dict[str, Passage]
) -> None:
    asked = Counter(query.expected_passage_id for query in query_set.queries)
    too_few = {pid: asked[pid] for pid in passages if asked[pid] < MIN_QUERIES_PER_PASSAGE}
    assert not too_few


def test_query_texts_are_unique(query_set: QuerySet) -> None:
    texts = [" ".join(words(query.query)) for query in query_set.queries]
    assert len(set(texts)) == len(texts)


def test_no_query_is_copied_from_its_passage(
    query_set: QuerySet, passages: dict[str, Passage]
) -> None:
    runs = {
        query.query_id: longest_shared_run(query.query, passages[query.expected_passage_id].text)
        for query in query_set.queries
    }
    copied = {query_id: run for query_id, run in runs.items() if run > MAX_SHARED_RUN}
    assert not copied, f"queries sharing more than {MAX_SHARED_RUN} words in a row: {copied}"


def test_the_note_says_the_queries_are_unreviewed_drafts(query_set: QuerySet) -> None:
    assert "not yet reviewed" in query_set.note.lower()
