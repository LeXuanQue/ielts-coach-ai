"""Shared pytest fixtures."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from ielts_coach.api.main import create_app
from ielts_coach.config import Settings, get_settings
from ielts_coach.schemas import Passage
from ielts_coach.validation import load_passages

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"


@pytest.fixture(scope="session")
def passages() -> dict[str, Passage]:
    """The 3 fixture passages, keyed by passage_id."""
    report = load_passages(FIXTURES_DIR / "passages")
    assert report.is_ok, report.format()
    return {p.passage_id: p for p in report.valid}


@pytest.fixture
def test_settings(tmp_path: Path) -> Settings:
    """Settings pointing at throwaway storage so tests never touch ./data."""
    return Settings(
        _env_file=None,
        chroma_dir=tmp_path / "chroma",
        passages_dir=FIXTURES_DIR / "passages",
        sqlite_url=f"sqlite:///{(tmp_path / 'test.db').as_posix()}",
    )


@pytest.fixture
def client(test_settings: Settings) -> Iterator[TestClient]:
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: test_settings
    with TestClient(app) as test_client:
        yield test_client
