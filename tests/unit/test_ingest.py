"""Tests for the ingest pipeline, with a paragraph chunker standing in for the real one."""

import json
from pathlib import Path

import pytest

from ielts_coach.rag.store import ChunkStore, make_client
from ielts_coach.schemas import Chunk, Passage
from ielts_coach.scripts import ingest
from tests.conftest import FIXTURES_DIR
from tests.fakes import FakeEmbedder, paragraph_chunker


@pytest.fixture
def store(tmp_path: Path) -> ChunkStore:
    return ChunkStore(make_client(tmp_path / "chroma"), FakeEmbedder())


def test_ingest_passages_stores_all_chunks(store: ChunkStore, passages: dict[str, Passage]) -> None:
    summary = ingest.ingest_passages(list(passages.values()), store, chunker=paragraph_chunker)

    assert summary == ingest.IngestSummary(passages=3, chunks=15)
    assert store.count() == 15


def test_reingesting_is_idempotent(store: ChunkStore, passages: dict[str, Passage]) -> None:
    ingest.ingest_passages(list(passages.values()), store, chunker=paragraph_chunker)
    ingest.ingest_passages(list(passages.values()), store, chunker=paragraph_chunker)

    assert store.count() == 15


def test_reingesting_a_shorter_passage_removes_stale_chunks(
    store: ChunkStore, passages: dict[str, Passage]
) -> None:
    original = passages["p_001"]
    two_paragraphs = "\n\n".join(original.text.split("\n\n")[:2])
    shorter = original.model_copy(update={"text": two_paragraphs, "questions": ()})

    ingest.ingest_passages([original], store, chunker=paragraph_chunker)
    ingest.ingest_passages([shorter], store, chunker=paragraph_chunker)

    assert store.count() == 2


# --- CLI -------------------------------------------------------------------


@pytest.fixture
def cli_store(monkeypatch: pytest.MonkeyPatch, store: ChunkStore) -> ChunkStore:
    """Route the CLI to the temp store and the stand-in chunker."""
    monkeypatch.setattr(ingest, "build_store", lambda: store)
    monkeypatch.setattr(ingest, "chunk_passage", paragraph_chunker)
    return store


def test_cli_ingests_valid_directory(
    cli_store: ChunkStore, capsys: pytest.CaptureFixture[str]
) -> None:
    code = ingest.main(["--passages-dir", str(FIXTURES_DIR / "passages")])

    assert code == 0
    assert cli_store.count() == 15
    assert "3 passage(s), 15 chunk(s)" in capsys.readouterr().out


def test_cli_ingests_valid_files_but_exits_1_on_invalid_ones(
    cli_store: ChunkStore, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    data_dir = tmp_path / "passages"
    data_dir.mkdir()
    good = json.loads((FIXTURES_DIR / "passages" / "p_002.json").read_text(encoding="utf-8"))
    (data_dir / "good.json").write_text(json.dumps(good), encoding="utf-8")
    (data_dir / "bad.json").write_text("{", encoding="utf-8")

    code = ingest.main(["--passages-dir", str(data_dir)])

    out = capsys.readouterr().out
    assert code == 1
    assert cli_store.count() == 5
    assert "bad.json" in out


def test_cli_reports_missing_directory(
    cli_store: ChunkStore, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = ingest.main(["--passages-dir", str(tmp_path / "nope")])

    assert code == 2
    assert "not found" in capsys.readouterr().out


def test_cli_explains_when_chunker_is_not_implemented(
    cli_store: ChunkStore, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def not_ready(text: str, passage_id: str) -> list[Chunk]:
        raise NotImplementedError("TODO(leader)")

    monkeypatch.setattr(ingest, "chunk_passage", not_ready)

    code = ingest.main(["--passages-dir", str(FIXTURES_DIR / "passages")])

    assert code == 1
    assert "docs/LEARNING.md" in capsys.readouterr().out
