"""Tests for /learners, /passages, /score and /learners/{id}/progress."""

from fastapi.testclient import TestClient


def _create_learner(client: TestClient) -> int:
    response = client.post("/learners", json={"name": "Linh", "target_band": 7.0})
    assert response.status_code == 201
    return int(response.json()["id"])


def _score(client: TestClient, learner_id: int, question_id: str, answer: str) -> dict:
    response = client.post(
        "/score",
        json={
            "learner_id": learner_id,
            "question_id": question_id,
            "user_answer": answer,
            "module": "reading",
        },
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_create_learner(client: TestClient) -> None:
    response = client.post("/learners", json={"name": "Linh", "target_band": 7.5})

    body = response.json()
    assert response.status_code == 201
    assert body["name"] == "Linh"
    assert body["target_band"] == 7.5
    assert body["id"] >= 1


def test_create_learner_rejects_bad_band(client: TestClient) -> None:
    response = client.post("/learners", json={"name": "Linh", "target_band": 12})

    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"


def test_list_passages_returns_metadata_and_filters(client: TestClient) -> None:
    everything = client.get("/passages").json()
    environment = client.get("/passages", params={"topic": "environment"}).json()
    none = client.get("/passages", params={"topic": "environment", "difficulty": "band_5_6"}).json()

    assert len(everything) == 3
    assert "text" not in everything[0]
    assert [p["passage_id"] for p in environment] == ["p_001"]
    assert environment[0]["question_count"] == 7
    assert none == []


def test_list_passages_rejects_unknown_topic(client: TestClient) -> None:
    assert client.get("/passages", params={"topic": "cooking"}).status_code == 422


def test_score_correct_answer(client: TestClient) -> None:
    learner_id = _create_learner(client)

    body = _score(client, learner_id, "p_001_q01", "t")

    assert body["is_correct"] is True
    assert body["error_type"] is None
    assert body["correct_answer"] == "TRUE"


def test_score_wrong_answer_reports_error_type(client: TestClient) -> None:
    learner_id = _create_learner(client)

    body = _score(client, learner_id, "p_001_q02", "true")

    assert body["is_correct"] is False
    assert body["error_type"] == "not_given_confusion"
    assert body["explanation"]


def test_score_unknown_learner_or_question_is_404(client: TestClient) -> None:
    learner_id = _create_learner(client)
    payload = {"learner_id": learner_id, "question_id": "p_001_q99", "user_answer": "x"}

    no_question = client.post("/score", json={**payload, "module": "reading"})
    valid_question = {**payload, "question_id": "p_001_q01", "module": "reading"}
    no_learner = client.post("/score", json={**valid_question, "learner_id": 999})

    assert no_question.status_code == 404
    assert no_learner.status_code == 404
    assert no_question.json()["code"] == "http_404"


def test_progress_aggregates_by_skill_and_type(client: TestClient) -> None:
    learner_id = _create_learner(client)
    _score(client, learner_id, "p_001_q01", "TRUE")  # detail, tfng, correct
    _score(client, learner_id, "p_001_q03", "TRUE")  # detail, tfng, wrong
    _score(client, learner_id, "p_001_q04", "ii")  # main_idea, matching, correct

    body = client.get(f"/learners/{learner_id}/progress").json()

    assert body["total_attempts"] == 3
    assert body["by_skill_tag"]["detail"] == {"attempts": 2, "correct": 1, "accuracy": 0.5}
    assert body["by_skill_tag"]["main_idea"]["accuracy"] == 1.0
    assert body["by_question_type"]["true_false_notgiven"]["attempts"] == 2
    assert body["by_question_type"]["matching_heading"]["correct"] == 1


def test_progress_for_new_learner_is_empty(client: TestClient) -> None:
    learner_id = _create_learner(client)

    body = client.get(f"/learners/{learner_id}/progress").json()

    assert body["total_attempts"] == 0
    assert body["by_skill_tag"] == {}


def test_progress_unknown_learner_is_404(client: TestClient) -> None:
    assert client.get("/learners/999/progress").status_code == 404
