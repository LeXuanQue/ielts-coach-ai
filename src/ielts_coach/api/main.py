"""FastAPI application factory and the shared ``{detail, code}`` error envelope."""

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from ielts_coach.api.routes import (
    health,
    learners,
    listening,
    passages,
    questions,
    score,
    speaking,
    vocab,
    writing,
)


async def _http_error_handler(_request: Request, exc: Exception) -> JSONResponse:
    # Registered only for StarletteHTTPException; the broad type keeps Starlette's signature.
    assert isinstance(exc, StarletteHTTPException)
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.detail, "code": f"http_{exc.status_code}"},
    )


async def _validation_error_handler(_request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)
    return JSONResponse(
        status_code=422,
        content={"detail": exc.errors(), "code": "validation_error"},
    )


def create_app() -> FastAPI:
    """Build the API. A factory (not a module global) lets tests get a fresh app each time."""
    app = FastAPI(title="IELTS Coach AI", version="0.2.0")
    app.add_exception_handler(StarletteHTTPException, _http_error_handler)
    app.add_exception_handler(RequestValidationError, _validation_error_handler)
    app.include_router(health.router)
    app.include_router(learners.router)
    app.include_router(passages.router)
    app.include_router(questions.router)
    app.include_router(score.router)
    app.include_router(vocab.router)
    app.include_router(listening.router)
    app.include_router(writing.router)
    app.include_router(speaking.router)
    return app


app = create_app()
