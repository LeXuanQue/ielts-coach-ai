"""Tests for POST /questions/generate with a fake LLM, plus scoring a generated question."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from ielts_coach.api.main import create_app
from ielts_coach.api.routes.questions import get_llm
from ielts_coach.config import Settings, get_settings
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
