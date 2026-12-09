"""Tests for vocab ingest, POST /vocab/quiz and scoring vocab answers."""

import random
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from ielts_coach.api.main import create_app
from ielts_coach.api.routes.vocab import get_rng
from ielts_coach.config import Settings, get_settings
from ielts_coach.rag.store import make_client
from ielts_coach.rag.vocab_store import VocabStore
from ielts_coach.scripts import ingest_vocab
from ielts_coach.validation import load_vocab
from tests.conftest import FIXTURES_DIR
from tests.fakes import FakeEmbedder


@pytest.fixture
def vocab_store(test_settings: Settings) -> VocabStore:
    """A store at the same path the API opens, filled with the 10 fixture entries."""
    store = VocabStore(make_client(test_settings.chroma_dir), FakeEmbedder())
    report = load_vocab(FIXTURES_DIR / "vocab")
    assert report.is_ok, report.format()
    store.add_entries(report.valid)
    return store


@pytest.fixture
def vocab_client(test_settings: Settings, vocab_store: VocabStore) -> Iterator[TestClient]:
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_rng] = lambda: random.Random(7)
    with TestClient(app) as test_client:
        yield test_client


def _learner(client: TestClient) -> int:
    return int(client.post("/learners", json={"name": "Linh", "target_band": 7}).json()["id"])


def _score(client: TestClient, learner: int, question_id: str, answer: str) -> dict:
    response = client.post(
        "/score",
        json={
            "learner_id": learner,
            "question_id": question_id,
            "user_answer": answer,
            "module": "vocab",
        },
    )
    assert response.status_code == 200, response.text
    return response.json()


# --- store ---------------------------------------------------------------------------


def test_store_filters_and_get(vocab_store: VocabStore) -> None:
    assert vocab_store.count() == 10
    assert [e.vocab_id for e in vocab_store.list_entries(topic="health")] == ["v_006", "v_007"]
    both = vocab_store.list_entries(topic="education", band_level="band_7_8")
    assert [e.vocab_id for e in both] == ["v_008"]
    assert len(vocab_store.list_entries()) == 10
    entry = vocab_store.get_entry("v_001")
    assert entry is not None
    assert entry.headword == "neglected"
    assert vocab_store.get_entry("v_999") is None


def test_store_needs_embedder_to_write(test_settings: Settings, vocab_store: VocabStore) -> None:
    read_only = VocabStore(make_client(test_settings.chroma_dir))
    entries = vocab_store.list_entries()

    with pytest.raises(RuntimeError, match="embedder"):
        read_only.add_entries(entries)
    assert read_only.add_entries([]) == 0
    assert read_only.count() == 10


def test_ingest_vocab_is_idempotent(
    test_settings: Settings, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    store = VocabStore(make_client(test_settings.chroma_dir), FakeEmbedder())
    monkeypatch.setattr(ingest_vocab, "build_store", lambda: store)
    args = ["--vocab-dir", str(FIXTURES_DIR / "vocab")]

    assert ingest_vocab.main(args) == 0
    assert ingest_vocab.main(args) == 0

    assert store.count() == 10
    assert "ingested 10 vocab entries" in capsys.readouterr().out


def test_ingest_vocab_reports_bad_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    store = VocabStore(make_client(tmp_path / "chroma"), FakeEmbedder())
    monkeypatch.setattr(ingest_vocab, "build_store", lambda: store)
    (tmp_path / "bad.json").write_text("{", encoding="utf-8")

    assert ingest_vocab.main(["--vocab-dir", str(tmp_path)]) == 1
    assert ingest_vocab.main(["--vocab-dir", str(tmp_path / "nope")]) == 2

    assert store.count() == 0
    assert "bad.json" in capsys.readouterr().out


# --- quiz ----------------------------------------------------------------------------


def test_quiz_items_have_options_but_no_answer(vocab_client: TestClient) -> None:
    response = vocab_client.post("/vocab/quiz", json={"topic": "environment", "n": 3})

    items = response.json()["items"]
    assert response.status_code == 200
    assert len(items) == 3
    for item in items:
        assert item["question_id"].endswith("_qdef")
        assert item["topic"] == "environment"
        assert len(item["options"]) == 4
        assert len(set(item["options"])) == 4
        assert "correct_answer" not in item


def test_quiz_with_n_equal_to_pool_uses_each_entry_once(vocab_client: TestClient) -> None:
    items = vocab_client.post("/vocab/quiz", json={"n": 10}).json()["items"]

    assert len(items) == 10  # every entry exactly once
    assert len({item["question_id"] for item in items}) == 10


def test_quiz_returns_fewer_items_when_filter_is_narrow(vocab_client: TestClient) -> None:
    items = vocab_client.post(
        "/vocab/quiz", json={"topic": "health", "band_level": "band_7_8", "n": 5}
    ).json()["items"]

    assert len(items) == 2
    assert all(len(item["options"]) == 4 for item in items)  # distractors come from all topics


def test_quiz_with_no_match_is_404(vocab_client: TestClient) -> None:
    response = vocab_client.post("/vocab/quiz", json={"topic": "cooking"})

    assert response.status_code == 404
    assert response.json()["code"] == "http_404"


def test_quiz_rejects_bad_input(vocab_client: TestClient) -> None:
    assert vocab_client.post("/vocab/quiz", json={"n": 0}).status_code == 422
    assert vocab_client.post("/vocab/quiz", json={"band_level": "band_9"}).status_code == 422


def test_quiz_on_empty_store_is_404(client: TestClient) -> None:
    assert client.post("/vocab/quiz", json={}).status_code == 404


# --- scoring -------------------------------------------------------------------------


def test_correct_vocab_answer_is_scored_and_explained(vocab_client: TestClient) -> None:
    learner = _learner(vocab_client)

    body = _score(vocab_client, learner, "v_001_qdef", "Neglected")

    assert body["is_correct"] is True
    assert body["error_type"] is None
    assert "neglected area" in body["explanation"]


def test_wrong_vocab_answer(vocab_client: TestClient) -> None:
    learner = _learner(vocab_client)

    body = _score(vocab_client, learner, "v_001_qdef", "insulation")

    assert body["is_correct"] is False
    assert body["error_type"] == "wrong_answer"
    assert body["correct_answer"] == "neglected"


def test_unknown_vocab_question_is_404(vocab_client: TestClient) -> None:
    learner = _learner(vocab_client)

    response = vocab_client.post(
        "/score",
        json={
            "learner_id": learner,
            "question_id": "v_999_qdef",
            "user_answer": "x",
            "module": "vocab",
        },
    )

    assert response.status_code == 404


def test_vocab_attempts_appear_in_progress(vocab_client: TestClient) -> None:
    learner = _learner(vocab_client)
    _score(vocab_client, learner, "v_001_qdef", "neglected")
    _score(vocab_client, learner, "v_002_qdef", "wrong")

    body = vocab_client.get(f"/learners/{learner}/progress").json()

    assert body["total_attempts"] == 2
    assert body["by_skill_tag"]["vocabulary"] == {"attempts": 2, "correct": 1, "accuracy": 0.5}
    assert body["by_question_type"]["vocab_quiz"]["attempts"] == 2


@pytest.mark.parametrize("bad_id", ["v_001", "v_001_qwrong"])
def test_score_rejects_malformed_vocab_question_id(vocab_client: TestClient, bad_id: str) -> None:
    learner = _learner(vocab_client)

    response = vocab_client.post(
        "/score",
        json={
            "learner_id": learner,
            "question_id": bad_id,
            "user_answer": "neglected",
            "module": "vocab",
        },
    )

    assert response.status_code == 404
