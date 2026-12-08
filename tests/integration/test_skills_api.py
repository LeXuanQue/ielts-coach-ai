"""Passages detail/search, Listening, Writing prompts/history, Speaking and progress.

LLM and ASR are always fakes; no network, no model downloads.
"""

import json
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from ielts_coach.api.main import create_app
from ielts_coach.api.routes.passages import get_chunk_store
from ielts_coach.api.routes.speaking import get_asr, get_speaking_llm
from ielts_coach.api.routes.writing import get_rubric_llm
from ielts_coach.config import Settings, get_settings
from ielts_coach.generation.question_gen import LLMUpstreamError
from ielts_coach.rag.store import ChunkStore, make_client
from ielts_coach.schemas import Passage
from ielts_coach.speaking.asr import ASRError, Transcription
from ielts_coach.speaking.metrics import TimedWord
from tests.fakes import FakeEmbedder, paragraph_chunker
from tests.unit.test_writing_grader import ESSAY, FakeRubricLLM, reply

ANSWER_KEYS = {"correct_answer", "accepted_variants", "explanation", "evidence"}
SPOKEN = "I live in Hanoi and I really love the food there"


class FakeASR:
    model_name = "fake-asr"

    def __init__(self, duration: float = 5.0, fail: bool = False) -> None:
        self.duration = duration
        self.fail = fail

    def transcribe(self, path: Path) -> Transcription:
        assert path.read_bytes()
        if self.fail:
            raise ASRError("no speech")
        timed = [TimedWord(w, i * 0.4, i * 0.4 + 0.3) for i, w in enumerate(SPOKEN.split())]
        return Transcription(text=SPOKEN, words=timed, duration_seconds=self.duration)


def speaking_reply(**extra: object) -> str:
    feedback = {"band": 6.0, "comment": "Good.", "quotes": ["love the food"]}
    return json.dumps(
        {
            "criteria": {
                "fluency_coherence": feedback,
                "lexical_resource": {**feedback, "band": 6.5, "quotes": []},
                "grammatical_range_accuracy": {**feedback, "band": 5.5, "quotes": []},
            },
            "strengths": ["Clear answer"],
            "improvements": ["Extend your answer"],
            **extra,
        }
    )


@pytest.fixture
def llm() -> FakeRubricLLM:
    return FakeRubricLLM()


@pytest.fixture
def asr() -> FakeASR:
    return FakeASR()


@pytest.fixture
def api(
    test_settings: Settings, llm: FakeRubricLLM, asr: FakeASR, passages: dict[str, Passage]
) -> Iterator[TestClient]:
    store = ChunkStore(make_client(test_settings.chroma_dir), FakeEmbedder())
    for passage in passages.values():
        store.add_chunks(paragraph_chunker(passage.text, passage.passage_id), passage)
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_rubric_llm] = lambda: llm
    app.dependency_overrides[get_speaking_llm] = lambda: llm
    app.dependency_overrides[get_asr] = lambda: asr
    app.dependency_overrides[get_chunk_store] = lambda: store
    with TestClient(app) as client:
        yield client


def new_learner(client: TestClient) -> int:
    return int(client.post("/learners", json={"name": "An", "target_band": 7}).json()["id"])


# --- passages ---------------------------------------------------------------


def test_passage_detail_has_text_and_no_answer_key(api: TestClient) -> None:
    body = api.get("/passages/p_001").json()

    assert body["text"]
    assert body["questions"]
    assert all(not ANSWER_KEYS & set(q) for q in body["questions"])


def test_unknown_passage_is_404(api: TestClient) -> None:
    assert api.get("/passages/p_999").status_code == 404


def test_search_returns_ranked_chunks(api: TestClient) -> None:
    response = api.post("/passages/search", json={"query": "hippocampus memory sleep", "k": 2})

    assert response.status_code == 200
    results = response.json()
    assert len(results) == 2
    assert results[0]["passage_id"] == "p_003"


def test_search_with_bad_filter_is_422(api: TestClient) -> None:
    response = api.post("/passages/search", json={"query": "sleep", "filters": {"colour": "red"}})
    assert response.status_code == 422


# --- listening --------------------------------------------------------------


def test_listening_list_and_detail_hide_answers_and_transcript(api: TestClient) -> None:
    items = api.get("/listening/items").json()
    assert [item["listening_id"] for item in items] == ["l_901"]
    assert "transcript" not in items[0]

    detail = api.get("/listening/items/l_901").json()
    assert "transcript" not in detail
    assert len(detail["questions"]) == 2
    assert all(not ANSWER_KEYS & set(q) for q in detail["questions"])


def test_listening_audio_is_served(api: TestClient) -> None:
    response = api.get("/listening/items/l_901/audio")

    assert response.status_code == 200
    assert response.headers["content-type"] == "audio/wav"
    assert response.content[:4] == b"RIFF"


def test_transcript_only_after_an_attempt(api: TestClient) -> None:
    learner = new_learner(api)
    url = f"/listening/items/l_901/transcript?learner_id={learner}"
    assert api.get(url).status_code == 403

    scored = api.post(
        "/score",
        json={
            "learner_id": learner,
            "question_id": "l_901_q01",
            "user_answer": "6",
            "module": "listening",
        },
    )
    assert scored.status_code == 200
    assert scored.json()["is_correct"] is True

    response = api.get(url)
    assert response.status_code == 200
    assert "six books" in response.json()["transcript"]


# --- writing ----------------------------------------------------------------


def test_writing_prompts_are_seeded(api: TestClient) -> None:
    prompts = api.get("/writing/prompts").json()
    assert [p["prompt_id"] for p in prompts] == ["w_901"]
    assert api.get("/writing/prompts?topic=health").json() == []


def test_writing_history_and_progress_band_trend(api: TestClient, llm: FakeRubricLLM) -> None:
    learner = new_learner(api)
    llm.replies = [reply()]
    submitted = api.post(
        "/writing/submit", json={"learner_id": learner, "prompt_id": "w_901", "essay_text": ESSAY}
    )
    assert submitted.status_code == 200

    history = api.get(f"/learners/{learner}/writing").json()
    assert len(history) == 1
    assert history[0]["overall_band"] == submitted.json()["overall_band"]

    progress = api.get(f"/learners/{learner}/progress").json()
    assert [p["overall_band"] for p in progress["writing_bands"]] == [history[0]["overall_band"]]


# --- speaking ---------------------------------------------------------------


def speak(client: TestClient, learner: int, filename: str = "answer.webm", prompt: str = "s_901"):
    return client.post(
        "/speaking/submit",
        data={"learner_id": str(learner), "prompt_id": prompt},
        files={"audio": (filename, b"fake-audio-bytes", "audio/webm")},
    )


def test_speaking_prompts_filter_by_part(api: TestClient) -> None:
    assert [p["prompt_id"] for p in api.get("/speaking/prompts?part=2").json()] == ["s_902"]


def test_speaking_submit_returns_partial_estimate(api: TestClient, llm: FakeRubricLLM) -> None:
    learner = new_learner(api)
    llm.replies = [speaking_reply()]

    response = speak(api, learner)

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["overall_band"] == 6.0  # mean of 6.0, 6.5, 5.5
    assert body["is_estimate"] is True and body["is_partial"] is True
    assert body["pronunciation"] is None
    assert body["metrics"]["word_count"] == len(SPOKEN.split())
    assert body["asr_model"] == "fake-asr"
    assert len(api.get(f"/learners/{learner}/speaking").json()) == 1


def test_speaking_rejects_unsupported_type(api: TestClient) -> None:
    response = speak(api, new_learner(api), filename="answer.txt")
    assert response.status_code == 415
    assert response.json()["code"] == "unsupported_audio_type"


def test_speaking_too_long_recording_is_413(api: TestClient, asr: FakeASR) -> None:
    asr.duration = 45 + 16
    response = speak(api, new_learner(api))
    assert response.status_code == 413
    assert response.json()["code"] == "audio_too_large"


def test_speaking_asr_failure_is_502(api: TestClient, asr: FakeASR) -> None:
    asr.fail = True
    response = speak(api, new_learner(api))
    assert response.status_code == 502
    assert response.json()["code"] == "asr_failed"


def test_speaking_quote_not_in_transcript_is_retried_then_502(
    api: TestClient, llm: FakeRubricLLM
) -> None:
    bad = json.loads(speaking_reply())
    bad["criteria"]["fluency_coherence"]["quotes"] = ["never said this"]
    llm.replies = [json.dumps(bad), json.dumps(bad)]

    response = speak(api, new_learner(api))

    assert response.status_code == 502
    assert response.json()["code"] == "llm_invalid_output"


# --- progress ---------------------------------------------------------------


def test_progress_groups_attempts_by_module(api: TestClient) -> None:
    learner = new_learner(api)
    for qid, answer in (("l_901_q01", "six"), ("l_901_q02", "A")):
        api.post(
            "/score",
            json={
                "learner_id": learner,
                "question_id": qid,
                "user_answer": answer,
                "module": "listening",
            },
        )

    progress = api.get(f"/learners/{learner}/progress").json()

    assert progress["by_module"]["listening"] == {"attempts": 2, "correct": 1, "accuracy": 0.5}


def test_score_rejects_cross_module_question_ids(api: TestClient) -> None:
    learner = new_learner(api)

    wrong_reading = api.post(
        "/score",
        json={
            "learner_id": learner,
            "question_id": "l_901_q01",
            "user_answer": "6",
            "module": "reading",
        },
    )
    wrong_listening = api.post(
        "/score",
        json={
            "learner_id": learner,
            "question_id": "p_001_q01",
            "user_answer": "TRUE",
            "module": "listening",
        },
    )

    assert wrong_reading.status_code == 404
    assert wrong_listening.status_code == 404


def test_speaking_validates_inputs_before_loading_asr_or_requiring_key(
    test_settings: Settings, passages: dict[str, Passage]
) -> None:
    called = False

    class GuardASR:
        model_name = "guard-asr"

        def transcribe(self, path: Path) -> Transcription:
            nonlocal called
            called = True
            raise AssertionError("ASR should not be called on invalid requests or missing key")

    app = create_app()
    app.dependency_overrides[get_settings] = lambda: test_settings  # no API key
    app.dependency_overrides[get_asr] = lambda: GuardASR()
    with TestClient(app) as client:
        learner = new_learner(client)
        bad_prompt = speak(client, learner, prompt="s_999")
        bad_type = speak(client, learner, filename="answer.txt")
        no_key = speak(client, learner)

    assert bad_prompt.status_code == 404
    assert bad_type.status_code == 415
    assert no_key.status_code == 503
    assert called is False


def test_speaking_upstream_error_returns_502(
    test_settings: Settings,
    asr: FakeASR,
    passages: dict[str, Passage],
    caplog: pytest.LogCaptureFixture,
) -> None:
    class FailingLLM:
        def complete(self, prompt: str, *, system: str | None = None) -> str:
            raise LLMUpstreamError("secret provider detail")

    app = create_app()
    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_speaking_llm] = lambda: FailingLLM()
    app.dependency_overrides[get_asr] = lambda: asr
    with TestClient(app) as client:
        response = speak(client, new_learner(client))

    assert response.status_code == 502
    assert response.json()["code"] == "llm_upstream_error"
    assert "secret provider detail" not in response.json()["detail"]
    assert "secret provider detail" in caplog.text
