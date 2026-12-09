"""Retrieval evaluation (hit@k, MRR): scoring logic and query-file loading.

The search function is scripted, so these tests need no embedding model and no Chroma.
"""

import json
import re
from collections.abc import Sequence
from pathlib import Path

import pytest

from ielts_coach.evaluation.retrieval import (
    EvalQuery,
    EvalReport,
    evaluate,
    first_relevant_rank,
    format_comparison,
    load_query_set,
)
from ielts_coach.schemas import RetrievedChunk


def make_chunk(passage_id: str, index: int = 0) -> RetrievedChunk:
    return RetrievedChunk(
        passage_id=passage_id,
        chunk_index=index,
        text="some text",
        score=0.5,
        topic="health",
        difficulty="band_5_6",
        title="A title",
    )


def make_query(query_id: str = "q1", expected: str = "p_001", kind: str = "direct") -> EvalQuery:
    return EvalQuery.model_validate(
        {
            "query_id": query_id,
            "query": f"text of {query_id}",
            "expected_passage_id": expected,
            "kind": kind,
        }
    )


class ScriptedSearch:
    """Fake search: maps a query text to the passage ids it returns, best first."""

    def __init__(self, ranking: dict[str, list[str]], honour_limit: bool = True) -> None:
        self.ranking = ranking
        self.honour_limit = honour_limit
        self.calls: list[tuple[str, int]] = []

    def __call__(self, query: str, n: int) -> Sequence[RetrievedChunk]:
        self.calls.append((query, n))
        chunks = [make_chunk(pid, i) for i, pid in enumerate(self.ranking[query])]
        return chunks[:n] if self.honour_limit else chunks


# --- first_relevant_rank ---------------------------------------------------------------


def test_first_relevant_rank_is_one_based() -> None:
    assert first_relevant_rank(["p_002", "p_001", "p_001"], "p_001") == 2


def test_first_relevant_rank_is_none_when_the_passage_is_missing() -> None:
    assert first_relevant_rank(["p_002", "p_003"], "p_001") is None


def test_first_relevant_rank_is_none_for_no_results() -> None:
    assert first_relevant_rank([], "p_001") is None


# --- evaluate: scoring -------------------------------------------------------------------


def test_perfect_search_scores_one() -> None:
    queries = [make_query("q1", "p_001"), make_query("q2", "p_002")]
    search = ScriptedSearch({"text of q1": ["p_001"], "text of q2": ["p_002", "p_001"]})

    report = evaluate(queries, search)

    assert report.n == 2
    assert report.hit_at_k == 1.0
    assert report.mrr == 1.0


def test_rank_two_is_a_hit_and_scores_half_in_mrr() -> None:
    search = ScriptedSearch({"text of q1": ["p_009", "p_001"]})

    report = evaluate([make_query()], search)

    assert report.hit_at_k == 1.0
    assert report.mrr == 0.5


def test_rank_beyond_k_is_a_miss_but_still_counts_in_mrr() -> None:
    search = ScriptedSearch({"text of q1": ["p_009", "p_009", "p_009", "p_001"]})

    report = evaluate([make_query()], search, k=3, depth=10)

    assert report.hit_at_k == 0.0
    assert report.mrr == 0.25


def test_passage_never_retrieved_scores_zero() -> None:
    search = ScriptedSearch({"text of q1": ["p_009", "p_008"]})

    report = evaluate([make_query()], search)

    assert report.hit_at_k == 0.0
    assert report.mrr == 0.0


def test_results_beyond_depth_are_ignored() -> None:
    # A misbehaving search that returns more than it was asked for must not inflate MRR.
    search = ScriptedSearch({"text of q1": ["p_009"] * 5 + ["p_001"]}, honour_limit=False)

    report = evaluate([make_query()], search, k=3, depth=5)

    assert report.outcomes[0].rank is None
    assert report.mrr == 0.0


def test_scores_are_averaged_over_queries() -> None:
    queries = [make_query("q1"), make_query("q2"), make_query("q3")]
    search = ScriptedSearch(
        {
            "text of q1": ["p_001"],  # rank 1
            "text of q2": ["p_009", "p_001"],  # rank 2
            "text of q3": ["p_009"],  # not found
        }
    )

    report = evaluate(queries, search)

    assert report.hit_at_k == pytest.approx(2 / 3)
    assert report.mrr == pytest.approx((1 + 0.5 + 0) / 3)


def test_scores_are_split_by_query_kind() -> None:
    queries = [
        make_query("q1", kind="direct"),
        make_query("q2", kind="direct"),
        make_query("q3", kind="paraphrase"),
    ]
    search = ScriptedSearch(
        {
            "text of q1": ["p_001"],
            "text of q2": ["p_009"],
            "text of q3": ["p_009", "p_001"],
        }
    )

    report = evaluate(queries, search)

    assert report.by_kind["direct"].n == 2
    assert report.by_kind["direct"].hit_at_k == 0.5
    assert report.by_kind["paraphrase"].n == 1
    assert report.by_kind["paraphrase"].mrr == 0.5


def test_search_is_asked_for_depth_results() -> None:
    search = ScriptedSearch({"text of q1": ["p_001"]})

    evaluate([make_query()], search, k=3, depth=7)

    assert search.calls == [("text of q1", 7)]


def test_outcomes_keep_the_rank_and_the_first_k_passages() -> None:
    search = ScriptedSearch({"text of q1": ["p_009", "p_008", "p_001", "p_007"]})

    outcome = evaluate([make_query()], search, k=3).outcomes[0]

    assert outcome.rank == 3
    assert outcome.top_passage_ids == ("p_009", "p_008", "p_001")


def test_invalid_settings_are_rejected() -> None:
    search = ScriptedSearch({"text of q1": ["p_001"]})
    with pytest.raises(ValueError, match="k must be"):
        evaluate([make_query()], search, k=0)
    with pytest.raises(ValueError, match="depth"):
        evaluate([make_query()], search, k=5, depth=3)
    with pytest.raises(ValueError, match="at least one query"):
        evaluate([], search)


# --- evaluate: random baseline -----------------------------------------------------------


def test_random_baseline_is_the_chance_of_picking_a_relevant_chunk() -> None:
    # 10 chunks in total; p_001 owns 2 of them. Picking k=3 at random misses p_001 with
    # probability C(8,3)/C(10,3) = 56/120, so the chance of a hit is 64/120.
    # p_002 owns 8 chunks: only 2 chunks are not p_002, so 3 picks always include it.
    queries = [make_query("q1", "p_001"), make_query("q2", "p_002")]
    search = ScriptedSearch({"text of q1": ["p_001"], "text of q2": ["p_002"]})

    report = evaluate(queries, search, k=3, chunks_per_passage={"p_001": 2, "p_002": 8})

    assert report.random_hit_at_k == pytest.approx((64 / 120 + 1.0) / 2)


def test_random_baseline_is_absent_without_chunk_counts() -> None:
    search = ScriptedSearch({"text of q1": ["p_001"]})

    assert evaluate([make_query()], search).random_hit_at_k is None


# --- report text -------------------------------------------------------------------------


def test_report_text_shows_the_numbers_and_the_queries_that_missed() -> None:
    queries = [make_query("q1"), make_query("q2")]
    search = ScriptedSearch({"text of q1": ["p_001"], "text of q2": ["p_009", "p_008"]})

    text = evaluate(queries, search).format()

    assert "hit@3 = 0.50" in text
    assert "MRR = 0.50" in text
    assert "q2" in text
    assert "p_009" in text  # what was retrieved instead
    assert "q1" not in text.split("Not ranked first")[1]  # perfect queries are not listed


# --- load_query_set ----------------------------------------------------------------------


def write_queries(path: Path, queries: list[dict[str, str]], encoding: str = "utf-8") -> Path:
    path.write_text(json.dumps({"note": "test set", "queries": queries}), encoding=encoding)
    return path


def raw_query(query_id: str = "q1", kind: str = "direct") -> dict[str, str]:
    return {
        "query_id": query_id,
        "query": f"text of {query_id}",
        "expected_passage_id": "p_001",
        "kind": kind,
    }


def test_load_query_set_reads_a_valid_file(tmp_path: Path) -> None:
    path = write_queries(tmp_path / "q.json", [raw_query("q1"), raw_query("q2", "detail")])

    query_set = load_query_set(path)

    assert query_set.note == "test set"
    assert [q.query_id for q in query_set.queries] == ["q1", "q2"]
    assert query_set.queries[1].kind == "detail"


def test_load_query_set_accepts_a_byte_order_mark(tmp_path: Path) -> None:
    path = write_queries(tmp_path / "q.json", [raw_query()], encoding="utf-8-sig")

    assert len(load_query_set(path).queries) == 1


def test_load_query_set_rejects_duplicate_ids(tmp_path: Path) -> None:
    path = write_queries(tmp_path / "q.json", [raw_query("q1"), raw_query("q1")])

    with pytest.raises(ValueError, match="duplicate"):
        load_query_set(path)


def test_load_query_set_rejects_an_unknown_kind(tmp_path: Path) -> None:
    path = write_queries(tmp_path / "q.json", [raw_query(kind="trick")])

    with pytest.raises(ValueError, match="kind"):
        load_query_set(path)


def test_load_query_set_rejects_an_empty_list(tmp_path: Path) -> None:
    path = write_queries(tmp_path / "q.json", [])

    with pytest.raises(ValueError, match="at least one"):
        load_query_set(path)


def test_load_query_set_rejects_invalid_json(tmp_path: Path) -> None:
    path = tmp_path / "q.json"
    path.write_text("{not json", encoding="utf-8")

    with pytest.raises(ValueError, match="not valid JSON"):
        load_query_set(path)


def test_load_query_set_reports_a_missing_file(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        load_query_set(tmp_path / "missing.json")


# --- format_comparison ---------------------------------------------------------------------


def two_reports() -> dict[str, EvalReport]:
    """Both methods find q1 first; for q2 the keyword method puts the right passage second."""
    queries = [make_query("q1", "p_001", "direct"), make_query("q2", "p_002", "paraphrase")]
    dense = ScriptedSearch({"text of q1": ["p_001"], "text of q2": ["p_002"]})
    keyword = ScriptedSearch({"text of q1": ["p_001"], "text of q2": ["p_009", "p_002"]})
    return {"embeddings": evaluate(queries, dense), "BM25": evaluate(queries, keyword)}


def numbers_in_row(text: str, method: str) -> list[str]:
    row = next(line for line in text.splitlines() if line.startswith(method))
    return re.findall(r"\d\.\d\d", row)


def test_comparison_puts_both_methods_in_one_table() -> None:
    text = format_comparison(two_reports())

    assert numbers_in_row(text, "embeddings") == ["1.00", "1.00"]  # hit@3, MRR
    assert numbers_in_row(text, "BM25") == ["1.00", "0.75"]  # MRR = (1 + 1/2) / 2


def test_comparison_breaks_the_scores_down_by_kind() -> None:
    text = format_comparison(two_reports())

    row = next(line for line in text.splitlines() if "paraphrase" in line)
    assert "embeddings 1.00 / 1.00" in row
    assert "BM25 1.00 / 0.50" in row


def test_comparison_names_the_queries_only_one_method_ranks_first() -> None:
    text = format_comparison(two_reports())

    assert "Ranked first by embeddings but not by BM25: q2" in text
    assert "Ranked first by BM25 but not by embeddings: none" in text


def test_comparison_needs_exactly_two_reports() -> None:
    reports = two_reports()

    with pytest.raises(ValueError, match="exactly two"):
        format_comparison({"embeddings": reports["embeddings"]})


def test_comparison_rejects_reports_on_different_queries() -> None:
    reports = two_reports()
    other = evaluate([make_query("q9", "p_001")], ScriptedSearch({"text of q9": ["p_001"]}))

    with pytest.raises(ValueError, match="same queries"):
        format_comparison({"embeddings": reports["embeddings"], "BM25": other})
