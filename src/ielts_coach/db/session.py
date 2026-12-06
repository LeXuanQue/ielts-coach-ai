"""Engine creation, schema setup and the FastAPI session dependency."""

from collections.abc import Iterator
from functools import lru_cache
from pathlib import Path
from typing import Annotated

from fastapi import Depends
from sqlalchemy import Engine, create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from ielts_coach.config import Settings, get_settings
from ielts_coach.db.models import Base
from ielts_coach.db.repository import Repository


@lru_cache
def get_engine(url: str, passages_dir: Path) -> Engine:
    """Create the engine once per database, ensure the tables exist and seed the content.

    Passages come from ``passages_dir``; listening items, Writing and Speaking prompts from
    its sibling folders (``listening/``, ``writing/``, ``speaking/``) when they exist.
    Seeding here means the routes work without the raw JSON at request time.
    """
    database = make_url(url).database
    if database and database != ":memory:":
        Path(database).parent.mkdir(parents=True, exist_ok=True)

    engine = create_engine(url)
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        repo = Repository(session)
        repo.seed_from_directory(passages_dir)
        repo.seed_content(passages_dir.parent)
    return engine


def get_repository(settings: Annotated[Settings, Depends(get_settings)]) -> Iterator[Repository]:
    """FastAPI dependency: one repository (and session) per request."""
    engine = get_engine(settings.sqlite_url, settings.passages_dir)
    with Session(engine) as session:
        yield Repository(session)
