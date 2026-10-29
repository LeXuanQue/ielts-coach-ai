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

## Validate data files

Before adding new passages or vocab, check them against the schemas:

```bash
uv run python -m ielts_coach.scripts.validate_data
```

Every problem is listed as `file -> field: message` (e.g. `p_002.json -> questions.4.type: ...`);
valid files are still accepted. Exit code is 1 if anything is invalid. Rules worth knowing:

- `source` is mandatory — only original, self-written texts (no copyrighted IELTS books).
- `question_id` must start with `<passage_id>_q` (e.g. `p_001_q03`).
- `evidence` (optional) must be quoted verbatim from `text`, and must be `null` for NOT GIVEN.
- A vocab file may contain one entry or a list of entries.

## Ingest passages into the vector store

```bash
uv run python -m ielts_coach.scripts.ingest
```

Validates `data/raw/passages`, chunks each passage, embeds the chunks with MiniLM and
upserts them into Chroma (`CHROMA_DIR`). Safe to re-run. The first run downloads the
model (~90 MB) into the Hugging Face cache — set `HF_HOME` (e.g. `F:\.hf-cache`) to keep
it off a full C: drive.

> Needs `rag/chunking.py` to be implemented first (see `docs/LEARNING.md`); until then
> the command prints a TODO(leader) message and exits with code 1.

## Ingest vocabulary

```bash
uv run python -m ielts_coach.scripts.ingest_vocab
```

Validates `data/raw/vocab` and upserts the entries into their own Chroma collection
(`vocab`). Safe to re-run, and it does not need `rag/chunking.py`. After that,
`POST /vocab/quiz` returns multiple-choice items, and the answers are scored with
`POST /score` using `"module": "vocab"`.

## Checks (must pass before reporting a phase done)

```bash
uv run ruff check
uv run ruff format --check
uv run mypy src
uv run pytest -m "not needs_rag_core"
```

Tests marked `needs_rag_core` depend on the RAG core (`rag/chunking.py`,
`rag/retriever.py`), which is still in progress; they stay deselected until then.
See `docs/LEARNING.md`.

The one test that loads the real embedding model is skipped by default; run it with
`RUN_SLOW=1` (PowerShell: `$env:RUN_SLOW='1'`). All other tests use a fake embedder and
never touch the network.

## Layout

```
src/ielts_coach/   config, schemas, rag/, generation/, scoring/, db/, api/, scripts/
ui/                Streamlit demo (calls the API only)
data/raw/          passages/ and vocab/ JSON (original, self-written content only)
tests/             unit/, integration/, fixtures/, fakes.py (FakeEmbedder, paragraph_chunker)
docs/LEARNING.md   study notes for the RAG core functions
```
