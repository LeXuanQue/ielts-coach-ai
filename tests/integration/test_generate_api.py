"""Tests for POST /questions/generate with a fake LLM, plus scoring a generated question."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from ielts_coach.api.main import create_app
from ielts_coach.api.routes.questions import get_llm
from ielts_coach.config import Settings, get_settings
from ielts_coach.generation.question_gen import LLMUpstreamError
from tests.unit.test_question_gen import EVIDENCE, FakeLLM, item, reply


@pytest.fixture
def llm() -> FakeLLM:
    return FakeLLM()


@pytest.fixture
def llm_client(test_settings: Settings, llm: FakeLLM) -> Iterator[TestClient]:
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_llm] = lambda: llm
    with TestClient(app) as test_client:
        yield test_client


def generate(client: TestClient, **body: object):
    return client.post("/questions/generate", json={"passage_id": "p_001", "n": 1, **body})


def test_generates_and_caches(llm_client: TestClient, llm: FakeLLM) -> None:
    llm.replies = [reply(item())]

    first = generate(llm_client)
    second = generate(llm_client)  # would raise IndexError if the LLM were called again

    assert first.status_code == 200
    assert first.json()["cached"] is False
    assert first.json()["questions"][0]["question_id"] == "p_001_q50"
    assert second.json()["cached"] is True
    assert second.json()["questions"] == first.json()["questions"]
    assert len(llm.prompts) == 1


def test_cache_miss_when_more_questions_requested(llm_client: TestClient, llm: FakeLLM) -> None:
    llm.replies = [reply(item()), reply(item(), item(question_text="Another statement."))]

    generate(llm_client)
    bigger = generate(llm_client, n=2)

    assert bigger.json()["cached"] is False
    assert len(bigger.json()["questions"]) == 2
    assert len(llm.prompts) == 2


def test_hallucinated_evidence_returns_502_and_is_not_cached(
    llm_client: TestClient, llm: FakeLLM
) -> None:
    bad = reply(item(evidence="Green roofs were invented in Norway in 1850."))
    llm.replies = [bad, bad, reply(item())]

    rejected = generate(llm_client)
    recovered = generate(llm_client)

    assert rejected.status_code == 502
    assert rejected.json()["code"] == "http_502"
    assert "not found verbatim" in rejected.json()["detail"]
    assert recovered.status_code == 200
    assert recovered.json()["cached"] is False


def test_unknown_passage_is_404(llm_client: TestClient) -> None:
    response = llm_client.post("/questions/generate", json={"passage_id": "p_999"})

    assert response.status_code == 404


def test_invalid_request_is_422(llm_client: TestClient) -> None:
    assert generate(llm_client, n=0).status_code == 422
    assert generate(llm_client, types=["essay"]).status_code == 422
    assert generate(llm_client, types=[]).status_code == 422


def test_missing_api_key_is_503(client: TestClient) -> None:
    # No LLM override here: test_settings has no ANTHROPIC_API_KEY.
    response = client.post("/questions/generate", json={"passage_id": "p_001"})

    assert response.status_code == 503
    assert "ANTHROPIC_API_KEY" in response.json()["detail"]


def test_generated_question_can_be_scored(llm_client: TestClient, llm: FakeLLM) -> None:
    llm.replies = [reply(item(correct_answer="FALSE", evidence=EVIDENCE))]
    question_id = generate(llm_client).json()["questions"][0]["question_id"]
    learner = llm_client.post("/learners", json={"name": "Linh", "target_band": 7}).json()["id"]

    response = llm_client.post(
        "/score",
        json={
            "learner_id": learner,
            "question_id": question_id,
            "user_answer": "f",
            "module": "reading",
        },
    )

    assert response.status_code == 200
    assert response.json()["is_correct"] is True


def test_generating_new_type_appends_ids_and_keeps_old_cached(
    llm_client: TestClient, llm: FakeLLM
) -> None:
    fb = item(
        type="fill_blank",
        question_text="A green roof behaves more like a ______. Write ONE WORD ONLY.",
        correct_answer="sponge",
    )
    llm.replies = [reply(item()), reply(fb)]

    first = generate(llm_client, types=["true_false_notgiven"])
    second = generate(llm_client, types=["fill_blank"])

    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json()["questions"][0]["question_id"] == "p_001_q50"
    assert second.json()["questions"][0]["question_id"] == "p_001_q51"

    learner = llm_client.post("/learners", json={"name": "Linh", "target_band": 7}).json()["id"]
    scored_old = llm_client.post(
        "/score",
        json={
            "learner_id": learner,
            "question_id": "p_001_q50",
            "user_answer": "TRUE",
            "module": "reading",
        },
    )
    assert scored_old.status_code == 200
    assert scored_old.json()["is_correct"] is True


def test_cache_hit_and_404_work_without_api_key(test_settings: Settings, llm: FakeLLM) -> None:
    llm.replies = [reply(item())]
    seeded_app = create_app()
    seeded_app.dependency_overrides[get_settings] = lambda: test_settings
    seeded_app.dependency_overrides[get_llm] = lambda: llm
    with TestClient(seeded_app) as seeded_client:
        assert generate(seeded_client).status_code == 200

    no_key_app = create_app()
    no_key_app.dependency_overrides[get_settings] = lambda: test_settings
    with TestClient(no_key_app) as no_key_client:
        cached = generate(no_key_client)
        missing = no_key_client.post("/questions/generate", json={"passage_id": "p_999"})

    assert cached.status_code == 200
    assert cached.json()["cached"] is True
    assert missing.status_code == 404


def test_upstream_error_returns_502_envelope(
    test_settings: Settings, caplog: pytest.LogCaptureFixture
) -> None:
    class FailingLLM:
        def complete(self, prompt: str) -> str:
            raise LLMUpstreamError("secret provider detail")

    app = create_app()
    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_llm] = lambda: FailingLLM()
    with TestClient(app) as client:
        response = generate(client)

    assert response.status_code == 502
    assert response.json()["code"] == "llm_upstream_error"
    assert "secret provider detail" not in response.json()["detail"]
    assert "secret provider detail" in caplog.text


def test_overlapping_generation_is_scored_with_its_own_key(test_settings: Settings) -> None:
    """A second request for the same passage finishes while the first waits for the model."""
    types = ["true_false_notgiven"]

    class NestedRequestLLM:
        calls = 0

        def complete(self, prompt: str) -> str:
            self.calls += 1
            if self.calls > 1:
                return reply(item(question_text="Theirs.", correct_answer="FALSE"))
            assert generate(client, types=types).status_code == 200
            return reply(item(question_text="Mine.", correct_answer="TRUE"))

    llm = NestedRequestLLM()
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_llm] = lambda: llm
    with TestClient(app) as client:
        mine = generate(client, types=types).json()["questions"][0]
        learner = client.post("/learners", json={"name": "Linh", "target_band": 7}).json()["id"]
        scored = client.post(
            "/score",
            json={
                "learner_id": learner,
                "question_id": mine["question_id"],
                "user_answer": "TRUE",
                "module": "reading",
            },
        )

    assert mine["question_text"] == "Mine."
    assert scored.json()["is_correct"] is True
