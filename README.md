# IELTS Coach AI

AI coaching system for IELTS learners. **MVP scope: Reading + Vocabulary.**

- Passages are retrieved with RAG (ChromaDB + `all-MiniLM-L6-v2`).
- An LLM (Claude) *generates* questions and *explains* answers.
- Answers are scored by **deterministic rules, never by the LLM**.

See `docs/SPEC.md` for the full spec, data contracts, and phase plan.

## Requirements

- [uv](https://docs.astral.sh/uv/) ≥ 0.4 (it installs Python 3.11 for you)
- Git

## Setup

```bash
git clone <repo-url> ielts-coach-ai
cd ielts-coach-ai
uv sync                      # creates .venv with Python 3.11 + all deps
cp .env.example .env         # Windows PowerShell: Copy-Item .env.example .env
```

Fill `ANTHROPIC_API_KEY` in `.env` (only needed from Phase 4, question generation).

> Low disk space on C:? Set `UV_CACHE_DIR` to another drive before `uv sync`,
> e.g. `$env:UV_CACHE_DIR='F:\.uv-cache'`.

## Run the API

```bash
uv run uvicorn ielts_coach.api.main:app --reload
```

Then open <http://127.0.0.1:8000/health> — expect
`{"status":"ok","components":{"sqlite":true,"chroma":true}}`.
Interactive docs: <http://127.0.0.1:8000/docs>.

## Checks (must pass before reporting a phase done)

```bash
uv run ruff check
uv run ruff format --check
uv run mypy src
uv run pytest -m "not needs_rag_core"
```

Tests marked `needs_rag_core` depend on the RAG core (`rag/chunking.py`,
`rag/retriever.py`), which is still in progress; they stay deselected until then.

## Layout

```
src/ielts_coach/   config, schemas, rag/, generation/, scoring/, db/, api/, scripts/
ui/                Streamlit demo (calls the API only)
data/raw/          passages/ and vocab/ JSON (original, self-written content only)
tests/             unit/, integration/, fixtures/
```
