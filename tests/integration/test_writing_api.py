"""POST /writing/submit with a fake LLM (docs/SPEC.md §6.6, §7, §14). No network."""

from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from ielts_coach.api.main import create_app
from ielts_coach.api.routes.writing import get_rubric_llm
from ielts_coach.api.routes.writing import router as writing_router
from ielts_coach.config import Settings, get_settings
from ielts_coach.db.models import WritingSubmissionRow
from ielts_coach.db.repository import Repository
from ielts_coach.db.session import get_engine
from ielts_coach.generation.question_gen import LLMUpstreamError
from ielts_coach.schemas import WritingPrompt
from ielts_coach.writing.grader import count_words
from tests.unit.test_writing_grader import ESSAY, FakeRubricLLM, reply

PROMPT = WritingPrompt(
    prompt_id="w_001",
    task="task_2",
    topic="education",
    prompt_text="Some people think university education should be free. Discuss.",
    min_words=250,
    time_limit_minutes=40,
    source="Written by the team for tests",
    license="original",
)


def make_app() -> FastAPI:
    """The real app, plus the writing router if ``api/main.py`` does not register it yet."""
    app = create_app()
    if not any(getattr(route, "path", None) == "/writing/submit" for route in app.routes):
        app.include_router(writing_router)
    return app


@pytest.fixture
def llm() -> FakeRubricLLM:
    return FakeRubricLLM()


@pytest.fixture
def engine_session(test_settings: Settings) -> Iterator[Session]:
    engine = get_engine(test_settings.sqlite_url, test_settings.passages_dir)
    with Session(engine) as session:
        Repository(session).upsert_writing_prompts([PROMPT])
        yield session


@pytest.fixture
def writing_client(
    test_settings: Settings, llm: FakeRubricLLM, engine_session: Session
) -> Iterator[TestClient]:
    app = make_app()
    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_rubric_llm] = lambda: llm
    with TestClient(app) as test_client:
        yield test_client


def learner(client: TestClient) -> int:
    response = client.post("/learners", json={"name": "Linh", "target_band": 7})
    return int(response.json()["id"])


def submit(client: TestClient, essay: str = ESSAY, **body: object):
    payload = {"learner_id": learner(client), "prompt_id": "w_001", "essay_text": essay, **body}
    return client.post("/writing/submit", json=payload)


def test_submit_returns_estimated_feedback_and_stores_it(
    writing_client: TestClient, llm: FakeRubricLLM, engine_session: Session
) -> None:
    llm.replies = [reply()]

    response = submit(writing_client)

    assert response.status_code == 200
    body = response.json()
    assert body["overall_band"] == 6.5
    assert body["is_estimate"] is True
    assert body["rubric_version"] == "WRITING_RUBRIC_V1"
    assert body["word_count"] == count_words(ESSAY)
    assert body["under_length"] is True  # the essay is far below min_words=250
    assert set(body["criteria"]) == {
        "task_response",
        "coherence_cohesion",
        "lexical_resource",
        "grammatical_range_accuracy",
    }

    row = engine_session.scalars(select(WritingSubmissionRow)).one()
    assert row.id == body["submission_id"]
    assert row.essay_text == ESSAY
    assert row.overall_band == 6.5
    assert row.criteria["task_response"]["band"] == 6.5


def test_invalid_output_twice_returns_502_and_stores_nothing(
    writing_client: TestClient, llm: FakeRubricLLM, engine_session: Session
) -> None:
    llm.replies = ["not json", "still not json"]

    response = submit(writing_client)

    assert response.status_code == 502
    assert response.json()["code"] == "llm_invalid_output"
    assert engine_session.scalars(select(WritingSubmissionRow)).first() is None


def test_invalid_output_once_is_retried(writing_client: TestClient, llm: FakeRubricLLM) -> None:
    llm.replies = ["not json", reply()]

    assert submit(writing_client).status_code == 200
    assert len(llm.prompts) == 2


@pytest.mark.parametrize(
    ("essay", "code"),
    [("Too short to grade.", "essay_too_short"), ("word " * 1001, "essay_too_long")],
)
def test_essay_length_limits_return_422_without_calling_the_llm(
    writing_client: TestClient, llm: FakeRubricLLM, essay: str, code: str
) -> None:
    response = submit(writing_client, essay=essay)

    assert response.status_code == 422
    assert response.json()["code"] == code
    assert llm.prompts == []


def test_unknown_prompt_or_learner_is_404(writing_client: TestClient) -> None:
    assert submit(writing_client, prompt_id="w_999").status_code == 404
    response = writing_client.post(
        "/writing/submit", json={"learner_id": 999, "prompt_id": "w_001", "essay_text": ESSAY}
    )
    assert response.status_code == 404


def test_missing_api_key_is_503(test_settings: Settings, engine_session: Session) -> None:
    app = make_app()
    app.dependency_overrides[get_settings] = lambda: test_settings  # no LLM override
    with TestClient(app) as client:
        response = submit(client)

    assert response.status_code == 503
    assert "ANTHROPIC_API_KEY" in response.json()["detail"]


def test_openai_provider_without_base_url_is_503_naming_the_setting(
    test_settings: Settings, engine_session: Session
) -> None:
    app = make_app()
    app.dependency_overrides[get_settings] = lambda: test_settings.model_copy(
        update={"llm_provider": "openai"}
    )
    with TestClient(app) as client:
        response = submit(client)

    assert response.status_code == 503
    assert "LLM_BASE_URL" in response.json()["detail"]


def test_missing_api_key_still_validates_inputs_first(
    test_settings: Settings, engine_session: Session
) -> None:
    app = make_app()
    app.dependency_overrides[get_settings] = lambda: test_settings
    with TestClient(app) as client:
        assert submit(client, prompt_id="w_999").status_code == 404
        short = submit(client, essay="Too short.")

    assert short.status_code == 422
    assert short.json()["code"] == "essay_too_short"


def test_writing_upstream_error_returns_502(
    test_settings: Settings, engine_session: Session, caplog: pytest.LogCaptureFixture
) -> None:
    class FailingLLM:
        def complete(self, prompt: str, *, system: str | None = None) -> str:
            raise LLMUpstreamError("secret provider detail")

    app = make_app()
    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_rubric_llm] = lambda: FailingLLM()
    with TestClient(app) as client:
        response = submit(client)

    assert response.status_code == 502
    assert response.json()["code"] == "llm_upstream_error"
    assert "secret provider detail" not in response.json()["detail"]
    assert "secret provider detail" in caplog.text
