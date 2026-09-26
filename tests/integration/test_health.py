"""Tests for GET /health and the shared error envelope."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from ielts_coach.api.routes import health


def test_health_ok_when_all_backends_reachable(client: TestClient) -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "components": {"sqlite": True, "chroma": True},
    }


def test_health_degraded_when_chroma_is_down(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(health, "check_chroma", lambda _path: False)

    response = client.get("/health")

    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "degraded"
    assert body["components"] == {"sqlite": True, "chroma": False}


def test_check_sqlite_returns_false_for_unreachable_db(tmp_path: Path) -> None:
    # The parent folder does not exist, so SQLite cannot create the file.
    bad_url = f"sqlite:///{(tmp_path / 'missing_dir' / 'x.db').as_posix()}"

    assert health.check_sqlite(bad_url) is False


def test_unknown_route_uses_error_envelope(client: TestClient) -> None:
    response = client.get("/does-not-exist")

    assert response.status_code == 404
    assert response.json() == {"detail": "Not Found", "code": "http_404"}
