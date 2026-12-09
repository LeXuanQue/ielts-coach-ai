"""The retrieval evaluation end to end: real chunker, real retriever, Chroma, fake embedder."""

import json
from pathlib import Path

import pytest

from ielts_coach.evaluation.retrieval import EvalQuery
from ielts_coach.rag.chunking import chunk_passage
from ielts_coach.rag.store import ChunkStore, make_client
from ielts_coach.schemas import Passage
from ielts_coach.scripts.eval_retrieval import main, run_bm25_evaluation, run_evaluation
from ielts_coach.validation import load_passages
from tests.fakes import FakeEmbedder

FIXTURE_PASSAGES = Path(__file__).resolve().parents[1] / "fixtures" / "passages"


def make_query(query_id: str, query: str, expected: str) -> EvalQuery:
    return EvalQuery.model_validate(
        {
            "query_id": query_id,
            "query": query,
            "expected_passage_id": expected,
            "kind": "direct",
        }
    )


@pytest.fixture
def passages() -> list[Passage]:
    report = load_passages(FIXTURE_PASSAGES)
    assert report.is_ok, report.format()
    return list(report.valid)


@pytest.fixture
def store(tmp_path: Path) -> ChunkStore:
    return ChunkStore(make_client(tmp_path / "chroma"), FakeEmbedder())


def test_obvious_queries_find_their_passage_first(
    store: ChunkStore, passages: list[Passage]
) -> None:
    queries = [
        make_query("q1", "evapotranspiration heat roof soil", "p_001"),
        make_query("q2", "battery charger pedals", "p_002"),
        make_query("q3", "hippocampus memory consolidation", "p_003"),
    ]

    report = run_evaluation(queries, passages, store, chunker=chunk_passage, k=3, depth=10)

    assert report.hit_at_k == 1.0
    assert report.mrr == 1.0


def test_the_report_includes_the_chance_baseline(
    store: ChunkStore, passages: list[Passage]
) -> None:
    queries = [make_query("q1", "battery charger pedals", "p_002")]

    report = run_evaluation(queries, passages, store, chunker=chunk_passage)

    assert report.random_hit_at_k is not None
    assert 0.0 < report.random_hit_at_k <= 1.0


def test_queries_about_a_missing_passage_are_rejected(
    store: ChunkStore, passages: list[Passage]
) -> None:
    queries = [make_query("q1", "anything", "p_999")]

    with pytest.raises(ValueError, match="p_999"):
        run_evaluation(queries, passages, store, chunker=chunk_passage)


def test_the_keyword_baseline_finds_obvious_queries_first(passages: list[Passage]) -> None:
    queries = [
        make_query("q1", "evapotranspiration heat roof soil", "p_001"),
        make_query("q2", "battery charger pedals", "p_002"),
        make_query("q3", "hippocampus memory consolidation", "p_003"),
    ]

    report = run_bm25_evaluation(queries, passages, chunker=chunk_passage, k=3, depth=10)

    assert report.hit_at_k == 1.0
    assert report.mrr == 1.0


def test_the_keyword_baseline_report_includes_the_chance_baseline(
    passages: list[Passage],
) -> None:
    queries = [make_query("q1", "battery charger pedals", "p_002")]

    report = run_bm25_evaluation(queries, passages, chunker=chunk_passage)

    assert report.random_hit_at_k is not None
    assert 0.0 < report.random_hit_at_k <= 1.0


def test_the_keyword_baseline_rejects_queries_about_a_missing_passage(
    passages: list[Passage],
) -> None:
    queries = [make_query("q1", "anything", "p_999")]

    with pytest.raises(ValueError, match="p_999"):
        run_bm25_evaluation(queries, passages, chunker=chunk_passage)


def test_main_accepts_the_compare_flag_and_still_checks_inputs_first(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = main(["--compare", "--queries", str(tmp_path / "missing.json")])

    assert code == 2
    assert "error" in capsys.readouterr().out.lower()


def test_main_reports_a_missing_query_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = main(["--queries", str(tmp_path / "missing.json")])

    assert code == 2
    assert "error" in capsys.readouterr().out.lower()


def test_main_stops_before_loading_a_model_when_a_passage_is_unknown(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    queries_file = tmp_path / "queries.json"
    queries_file.write_text(
        json.dumps(
            {
                "queries": [
                    {
                        "query_id": "q1",
                        "query": "anything",
                        "expected_passage_id": "p_999",
                        "kind": "direct",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )

    code = main(["--queries", str(queries_file), "--passages-dir", str(FIXTURE_PASSAGES)])

    assert code == 2
    assert "p_999" in capsys.readouterr().out
