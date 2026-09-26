"""End-to-end RAG: real chunker + real retriever + Chroma (fake embedder, no download).

Marked ``needs_rag_core``: runs green only once chunking.py and retriever.py are implemented.
"""

from pathlib import Path

import pytest

from ielts_coach.rag.chunking import chunk_passage
from ielts_coach.rag.retriever import retrieve
from ielts_coach.rag.store import ChunkStore, make_client
from ielts_coach.schemas import Passage
from ielts_coach.scripts.ingest import ingest_passages
from tests.fakes import FakeEmbedder

pytestmark = pytest.mark.needs_rag_core


@pytest.fixture
def store(tmp_path: Path, passages: dict[str, Passage]) -> ChunkStore:
    chunk_store = ChunkStore(make_client(tmp_path / "chroma"), FakeEmbedder())
    ingest_passages(list(passages.values()), chunk_store, chunker=chunk_passage)
    return chunk_store


def test_every_passage_is_ingested(store: ChunkStore, passages: dict[str, Passage]) -> None:
    for passage_id, passage in passages.items():
        results = retrieve("the", k=50, filters={"topic": passage.topic}, store=store)
        assert {r.passage_id for r in results} == {passage_id}


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("evapotranspiration heat roof soil", "p_001"),
        ("battery charger pedals", "p_002"),
        ("hippocampus memory consolidation", "p_003"),
    ],
)
def test_query_finds_the_right_passage(store: ChunkStore, query: str, expected: str) -> None:
    assert retrieve(query, k=1, store=store)[0].passage_id == expected
