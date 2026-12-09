"""End-to-end demo path through Streamlit AppTest and the FastAPI app with fakes."""

from __future__ import annotations

import random
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from streamlit.testing.v1 import AppTest

from ielts_coach.api.main import create_app
from ielts_coach.api.routes.passages import get_chunk_store
from ielts_coach.api.routes.speaking import get_asr, get_speaking_llm
from ielts_coach.api.routes.vocab import get_rng
from ielts_coach.api.routes.writing import get_rubric_llm
from ielts_coach.config import Settings, get_settings
from ielts_coach.rag.store import ChunkStore, make_client
from ielts_coach.rag.vocab_store import VocabStore
from ielts_coach.schemas import Passage
from ielts_coach.validation import load_vocab
from tests.conftest import FIXTURES_DIR
from tests.fakes import FakeEmbedder, paragraph_chunker
from tests.integration.test_skills_api import SPOKEN, FakeASR, speaking_reply
from tests.unit.test_writing_grader import ESSAY, FakeRubricLLM
from tests.unit.test_writing_grader import reply as writing_reply

ROOT = Path(__file__).resolve().parents[2]


@dataclass
class DemoBackend:
    client: TestClient
    llm: FakeRubricLLM
    asr: FakeASR
    settings: Settings


def _wire_ui_to_client(monkeypatch: pytest.MonkeyPatch, test_client: TestClient) -> None:
    """Point ui/api.py at an in-process FastAPI TestClient without starting a server."""
    monkeypatch.syspath_prepend(str(ROOT / "ui"))
    import api

    def fake_request(method: str, url: str, **kwargs: Any) -> Any:
        kwargs.pop("timeout", None)
        assert url.startswith(api.API_URL)
        path = url.removeprefix(api.API_URL)
        return test_client.request(method, path, **kwargs)

    monkeypatch.setattr(api.httpx, "request", fake_request)


def _build_client(
    test_settings: Settings,
    passages: dict[str, Passage],
    *,
    llm: FakeRubricLLM | None,
    asr: FakeASR,
) -> TestClient:
    chroma_client = make_client(test_settings.chroma_dir)
    chunk_store = ChunkStore(chroma_client, FakeEmbedder())
    for passage in passages.values():
        chunk_store.add_chunks(paragraph_chunker(passage.text, passage.passage_id), passage)

    vocab_store = VocabStore(chroma_client, FakeEmbedder())
    vocab_report = load_vocab(FIXTURES_DIR / "vocab")
    assert vocab_report.is_ok, vocab_report.format()
    vocab_store.add_entries(vocab_report.valid)

    app = create_app()
    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_chunk_store] = lambda: chunk_store
    app.dependency_overrides[get_asr] = lambda: asr
    app.dependency_overrides[get_rng] = lambda: random.Random(7)
    if llm is not None:
        app.dependency_overrides[get_rubric_llm] = lambda: llm
        app.dependency_overrides[get_speaking_llm] = lambda: llm
    return TestClient(app)


@pytest.fixture
def demo_backend(
    test_settings: Settings, passages: dict[str, Passage], monkeypatch: pytest.MonkeyPatch
) -> Iterator[DemoBackend]:
    llm = FakeRubricLLM()
    asr = FakeASR()
    with _build_client(test_settings, passages, llm=llm, asr=asr) as test_client:
        _wire_ui_to_client(monkeypatch, test_client)
        yield DemoBackend(client=test_client, llm=llm, asr=asr, settings=test_settings)


def _run_view_runner(view_name: str, learner_id: int, learner_name: str) -> None:
    import importlib

    import streamlit as st

    st.session_state.setdefault("learner_id", learner_id)
    st.session_state.setdefault("learner_name", learner_name)
    importlib.import_module(f"views.{view_name}").render()


def _run_view(view_name: str, learner_id: int, learner_name: str = "An") -> AppTest:
    """Render one Streamlit view with an active learner already in session_state."""
    return AppTest.from_function(
        _run_view_runner,
        default_timeout=30,
        args=(view_name, learner_id, learner_name),
    ).run()


def _create_learner_via_api(client: TestClient, name: str = "An") -> int:
    response = client.post("/learners", json={"name": name, "target_band": 7.0})
    assert response.status_code == 201
    return int(response.json()["id"])


def _submit_writing_essay(at: AppTest, essay: str = ESSAY) -> None:
    at.text_area(key="essay_w_901").input(essay)
    at.run()
    next(b for b in at.button if b.label == "Submit for feedback").click()
    at.run()


def _submit_speaking_audio(at: AppTest) -> None:
    at.audio_input(key="rec_s_901").upload("answer.wav", b"fake-audio-bytes", "audio/wav")
    at.run()
    next(b for b in at.button if b.label == "Get feedback").click()
    at.run()


def test_full_demo_flow(demo_backend: DemoBackend) -> None:
    # 1. Create a learner profile from the real ui/app.py sidebar.
    app_at = AppTest.from_file(str(ROOT / "ui" / "app.py"), default_timeout=30).run()
    assert not app_at.exception

    next(t for t in app_at.sidebar.text_input if t.label == "Name").input("An")
    next(b for b in app_at.sidebar.button if b.label == "Create profile").click()
    app_at.run()

    assert not app_at.exception
    learner_id = app_at.session_state["learner_id"]
    assert isinstance(learner_id, int) and learner_id >= 1
    assert app_at.session_state["learner_name"] == "An"
    assert any(f"Learner #{learner_id}: An" in s.value for s in app_at.sidebar.success)

    # 2. Reading: search by meaning, open a result, answer two questions, check score.
    app_at.text_input(key="r_query").input("hippocampus memory sleep")
    next(b for b in app_at.button if b.label == "Search").click()
    app_at.run()

    next(b for b in app_at.button if b.label == "Open p_003").click()
    app_at.run()

    assert not app_at.exception
    assert app_at.session_state["r_passage"] == "p_003"
    assert app_at.header[0].value == "Sleep and the Making of Memories"

    app_at.radio(key="a_p_003_q01").set_value("TRUE")
    app_at.radio(key="a_p_003_q02").set_value("FALSE")
    next(b for b in app_at.button if b.label == "Check answers").click()
    app_at.run()

    assert not app_at.exception
    assert any("Score: 2 / 7" in s.value for s in app_at.subheader)

    # 3. Vocabulary: take a short quiz and check answers.
    vocab_at = _run_view("vocab", learner_id)
    assert not vocab_at.exception

    next(n for n in vocab_at.number_input if n.label == "Questions").set_value(3)
    next(b for b in vocab_at.button if b.label == "New quiz").click()
    vocab_at.run()

    assert not vocab_at.exception
    assert len(vocab_at.session_state["v_items"]) == 3
    for radio in vocab_at.radio:
        radio.set_value(radio.options[0])
    next(b for b in vocab_at.button if b.label == "Check").click()
    vocab_at.run()

    assert not vocab_at.exception
    assert any(s.value.startswith("Score:") and s.value.endswith("/ 3") for s in vocab_at.subheader)

    # 4. Listening: transcript stays hidden until answers are submitted.
    listening_at = _run_view("listening", learner_id)
    assert not listening_at.exception
    assert not any("Transcript" in exp.label for exp in listening_at.expander)
    assert "six books" not in " ".join(m.value for m in listening_at.markdown)

    listening_at.text_input(key="la_l_901_q01").input("six")
    listening_at.radio(key="la_l_901_q02").set_value("C. Second floor")
    next(b for b in listening_at.button if b.label == "Check answers").click()
    listening_at.run()

    assert not listening_at.exception
    assert any("Score: 2 / 2" in s.value for s in listening_at.subheader)
    transcript_expander = next(exp for exp in listening_at.expander if "Transcript" in exp.label)
    assert "six books" in " ".join(m.value for m in transcript_expander.markdown)

    # 5. Writing: submit an essay and check the estimate label.
    demo_backend.llm.replies = [writing_reply()]
    writing_at = _run_view("writing", learner_id)
    assert not writing_at.exception
    _submit_writing_essay(writing_at)

    assert not writing_at.exception
    assert not writing_at.error
    band_metric = next(m for m in writing_at.metric if m.label == "Estimated Writing band")
    assert band_metric.value == "6.5"
    assert any("estimate" in c.value.lower() for c in writing_at.caption)

    # 6. Speaking: submit a recording and check transcript, metrics and estimate label.
    demo_backend.llm.replies = [speaking_reply()]
    speaking_at = _run_view("speaking", learner_id)
    assert not speaking_at.exception
    _submit_speaking_audio(speaking_at)

    assert not speaking_at.exception
    assert not speaking_at.error
    assert any(SPOKEN in m.value for m in speaking_at.markdown)
    metric_labels = {m.label for m in speaking_at.metric}
    assert {
        "Words / min",
        "Pauses ≥0.5 s",
        "Longest pause",
        "Fillers",
        "Variety (TTR)",
        "Estimated Speaking (partial: no pronunciation) band",
    } <= metric_labels
    assert any("estimate" in c.value.lower() for c in speaking_at.caption)

    # 7. Progress: attempts from steps 2-4 (Reading, Vocab, Listening) appear.
    progress_at = _run_view("progress", learner_id)
    assert not progress_at.exception
    total_metric = next(
        m for m in progress_at.metric if m.label == "Answers scored (Reading, Listening, Vocab)"
    )
    assert total_metric.value == "12"
    by_module = progress_at.dataframe[0].value
    assert by_module.loc["reading", "attempts"] == 7
    assert by_module.loc["vocab", "attempts"] == 3
    assert by_module.loc["listening", "attempts"] == 2


def test_writing_shows_clean_error_on_502(demo_backend: DemoBackend) -> None:
    learner_id = _create_learner_via_api(demo_backend.client)
    demo_backend.llm.replies = ["not json", "still not json"]
    at = _run_view("writing", learner_id)

    _submit_writing_essay(at)

    assert not at.exception
    assert len(at.error) == 1
    assert "llm_invalid_output" in at.error[0].value


def test_writing_shows_clean_error_on_503(
    test_settings: Settings, passages: dict[str, Passage], monkeypatch: pytest.MonkeyPatch
) -> None:
    with _build_client(test_settings, passages, llm=None, asr=FakeASR()) as client:
        _wire_ui_to_client(monkeypatch, client)
        learner_id = _create_learner_via_api(client)
        at = _run_view("writing", learner_id)

        _submit_writing_essay(at)

    assert not at.exception
    assert len(at.error) == 1
    assert "ANTHROPIC_API_KEY" in at.error[0].value
    assert "http_503" in at.error[0].value


def test_speaking_shows_clean_error_on_502(demo_backend: DemoBackend) -> None:
    learner_id = _create_learner_via_api(demo_backend.client)
    demo_backend.asr.fail = True
    at = _run_view("speaking", learner_id)

    _submit_speaking_audio(at)

    assert not at.exception
    assert len(at.error) == 1
    assert "asr_failed" in at.error[0].value


def test_speaking_shows_clean_error_on_503(
    test_settings: Settings, passages: dict[str, Passage], monkeypatch: pytest.MonkeyPatch
) -> None:
    with _build_client(test_settings, passages, llm=None, asr=FakeASR()) as client:
        _wire_ui_to_client(monkeypatch, client)
        learner_id = _create_learner_via_api(client)
        at = _run_view("speaking", learner_id)

        _submit_speaking_audio(at)

    assert not at.exception
    assert len(at.error) == 1
    assert "ANTHROPIC_API_KEY" in at.error[0].value
    assert "http_503" in at.error[0].value
