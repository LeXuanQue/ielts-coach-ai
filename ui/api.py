"""Tiny HTTP client for the FastAPI backend, shared by every page."""

import os
from typing import Any

import httpx
import streamlit as st

API_URL = os.environ.get("IELTS_API_URL", "http://127.0.0.1:8000")
# LLM grading can take two LLM calls (one retry) of up to LLM_TIMEOUT_SECONDS (180 s) each.
TIMEOUT = httpx.Timeout(420.0, connect=5.0)


class ApiError(Exception):
    def __init__(self, status: int, detail: Any, code: str | None = None) -> None:
        super().__init__(f"{status}: {detail}")
        self.status = status
        self.detail = detail
        self.code = code


def _request(method: str, path: str, **kwargs: Any) -> Any:
    try:
        response = httpx.request(method, f"{API_URL}{path}", timeout=TIMEOUT, **kwargs)
    except httpx.HTTPError as exc:
        raise ApiError(
            0, f"Cannot reach the API at {API_URL} ({exc}). Is uvicorn running?"
        ) from exc
    if response.status_code >= 400:
        try:
            body = response.json()
        except ValueError:
            body = {"detail": response.text}
        raise ApiError(response.status_code, body.get("detail"), body.get("code"))
    if response.headers.get("content-type", "").startswith("application/json"):
        return response.json()
    return response.content


def get(path: str, **params: Any) -> Any:
    clean = {k: v for k, v in params.items() if v not in (None, "", "Any")}
    return _request("GET", path, params=clean)


def post(path: str, json: dict[str, Any] | None = None, **kwargs: Any) -> Any:
    return _request("POST", path, json=json, **kwargs)


def show_error(exc: ApiError) -> None:
    detail = exc.detail if isinstance(exc.detail, str) else str(exc.detail)
    st.error(f"{detail}" + (f"  \n`{exc.code}`" if exc.code else ""))


def learner_id() -> int | None:
    return st.session_state.get("learner_id")


def require_learner() -> int:
    lid = learner_id()
    if lid is None:
        st.info("Create or select a learner profile in the sidebar first.")
        st.stop()
    return lid


TOPICS = [
    "Any",
    "environment",
    "technology",
    "health",
    "education",
    "society",
    "science",
    "history",
]
DIFFICULTIES = ["Any", "band_5_6", "band_6_7", "band_7_8"]
