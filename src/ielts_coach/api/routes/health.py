"""GET /health: liveness plus connectivity checks for SQLite and ChromaDB."""

import logging
from pathlib import Path
from typing import Annotated, Literal

import chromadb
from chromadb.config import Settings as ChromaSettings
from fastapi import APIRouter, Depends, Response, status
from pydantic import BaseModel
from sqlalchemy import create_engine, text

from ielts_coach.config import Settings, get_settings

logger = logging.getLogger(__name__)

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    """Overall status plus one boolean per backend."""

    status: Literal["ok", "degraded"]
    components: dict[str, bool]


def check_sqlite(url: str) -> bool:
    """Return True if a trivial query succeeds against the SQLite database."""
    try:
        engine = create_engine(url)
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
        finally:
            engine.dispose()
    except Exception:
        # Health checks must report failure, not crash the endpoint.
        logger.warning("SQLite health check failed", exc_info=True)
        return False
    return True


def check_chroma(path: Path) -> bool:
    """Return True if a persistent Chroma client can open ``path`` and answer a heartbeat."""
    try:
        client = chromadb.PersistentClient(
            path=str(path), settings=ChromaSettings(anonymized_telemetry=False)
        )
        client.heartbeat()
    except Exception:
        logger.warning("Chroma health check failed", exc_info=True)
        return False
    return True


@router.get("/health", response_model=HealthResponse)
def get_health(
    response: Response, settings: Annotated[Settings, Depends(get_settings)]
) -> HealthResponse:
    """Report whether the API and its storage backends are reachable.

    Returns 503 when any backend is down so monitors can alert on the status code alone.
    """
    components = {
        "sqlite": check_sqlite(settings.sqlite_url),
        "chroma": check_chroma(settings.chroma_dir),
    }
    if all(components.values()):
        return HealthResponse(status="ok", components=components)

    response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return HealthResponse(status="degraded", components=components)
