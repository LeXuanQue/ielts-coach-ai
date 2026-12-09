# IELTS Coach AI

AI coaching system for IELTS learners covering the four skills plus vocabulary.

| Skill | What the learner does | How it is scored |
|---|---|---|
| Reading | read a passage (or find one with RAG search), answer TFNG / headings / MCQ / gap-fill | deterministic rules |
| Listening | play a recording, answer gap-fill / MCQ, then see the transcript | deterministic rules |
| Vocabulary | multiple-choice quiz by topic and band | deterministic rules |
| Writing Task 2 | write an essay with word count and timer | LLM rubric (TR, CC, LR, GRA) → **estimated** band |
| Speaking Part 1/2 | record an answer in the browser | faster-whisper ASR + fluency metrics + LLM rubric → **estimated**, partial band (no pronunciation) |

- Passages are retrieved with RAG (ChromaDB + `all-MiniLM-L6-v2`).
- An LLM (Claude by default, or any OpenAI-compatible model) generates extra Reading questions (evidence-checked) and grades Writing/Speaking against a rubric.
  Its output is validated against a schema, retried once, and every band is labelled as an estimate.
- Reading, Listening and Vocab answers are scored by **deterministic rules, never by the LLM**.

See `docs/SPEC.md` for the spec, data contracts and API.

## Requirements

- [uv](https://docs.astral.sh/uv/) ≥ 0.4 (it installs Python 3.11 for you). If `uv` is not on your PATH,
  `python -m uv ...` works too.
- Git

## Quick start (≈ 10 minutes)

```bash
git clone <repo-url> ielts-coach-ai
cd ielts-coach-ai
uv sync --all-extras                     # deps + faster-whisper for Speaking
cp .env.example .env                     # PowerShell: Copy-Item .env.example .env
# set an LLM in .env (needed only for Writing, Speaking and question generation):
#   LLM_PROVIDER=anthropic + ANTHROPIC_API_KEY, or
#   LLM_PROVIDER=openai + LLM_BASE_URL + LLM_API_KEY + LLM_MODEL (Gemini, Groq, DeepSeek, Ollama)

uv run python -m ielts_coach.scripts.validate_data   # check every content file
uv run python -m ielts_coach.scripts.ingest          # passages -> Chroma (downloads MiniLM, ~90 MB)
uv run python -m ielts_coach.scripts.ingest_vocab    # vocab -> Chroma

uv run uvicorn ielts_coach.api.main:app              # terminal 1: API on :8000
uv run streamlit run ui/app.py                       # terminal 2: UI on :8501
```

Open <http://localhost:8501>, create a learner profile in the sidebar and pick a skill.
API docs: <http://127.0.0.1:8000/docs>. Health check: <http://127.0.0.1:8000/health>.
Both servers listen on this machine only; for the UI this is set in `.streamlit/config.toml`.

Without an LLM configured, Reading, Listening, Vocab and Progress work fully; Writing/Speaking
submissions return `503` naming the missing setting (`ANTHROPIC_API_KEY`, or `LLM_BASE_URL`
when `LLM_PROVIDER=openai`). The grading prompts were written for Claude: another model may
grade differently, so measure it (`eval_writing`) before quoting any accuracy.

The first Speaking submission downloads the faster-whisper `base.en` model (~140 MB) and takes
~20 s to load; later ones take a few seconds. Change the size with `ASR_MODEL` in `.env`.

> Low disk space on C:? Set `UV_CACHE_DIR` and `HF_HOME` to another drive first,
> e.g. `$env:UV_CACHE_DIR='F:\.uv-cache'; $env:HF_HOME='F:\.hf-cache'`.

## Content

All content lives in `data/raw/` and is loaded into SQLite on the API's first request.

| Folder | Contents | Count |
|---|---|---|
| `passages/` | Reading passages with hand-written questions and verbatim evidence | 8 |
| `listening/` + `audio/` | scripts, questions and WAV audio | 3 |
| `writing/` | Task 2 prompts | 15 |
| `speaking/` | Part 1 and Part 2 prompts (with cue cards) | 30 |
| `vocab/` | vocabulary entries | 50 |

Everything is original, written for this project (`license: "original"`). Vocabulary entries
`v_040` to `v_050` were drafted with an LLM and still need a teammate's review. Listening audio was
synthesised locally from the team's scripts with the Windows speech synthesizer. Crawled content
must follow `docs/DATA_SOURCES.md`: only allow-listed licences, with `source`, `source_url`,
`retrieved_at` and `attribution` filled in.

Rules the validator enforces (`uv run python -m ielts_coach.scripts.validate_data`):

- `source` and `license` are mandatory; non-original content also needs `source_url` and `retrieved_at`.
- `question_id` must start with `<passage_id>_q` / `<listening_id>_q` (e.g. `p_001_q03`).
- `evidence` must be quoted verbatim from the text/transcript, and `null` for NOT GIVEN.
- Listening questions are `fill_blank` or `multiple_choice` and always need evidence.

## Checks

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy src
uv run pytest
```

The LLM and ASR are always fakes in tests, so the suite needs no network and no API key.
The one test that loads the real embedding model is skipped by default; run it with
`RUN_SLOW=1` (PowerShell: `$env:RUN_SLOW='1'`).

Helper and evaluation scripts:

- `uv run python -m ielts_coach.scripts.preflight`: check data, Chroma collections, Listening audio, LLM settings, cached models, and API health before a demo.
- `uv run python -m ielts_coach.scripts.eval_retrieval --compare`: compare MiniLM embedding retrieval against the BM25 keyword baseline.
- `uv run python -m ielts_coach.scripts.eval_writing`: measure Writing grader MAE, signed error, and share within 0.5 band on human-banded essays.
- `uv run python -m ielts_coach.scripts.eval_stability`: measure Writing grader variance across repeated runs (`--all` or `--index`).
- `uv run python -m ielts_coach.scripts.eval_asr`: measure speech recognition WER on audio clips with matching `.txt` transcripts.
- `uv run python -m ielts_coach.scripts.report_wordcount`: count report section word budgets (prose total and table-inclusive total).
- `src/ielts_coach/scripts/make_listening_audio.ps1`: regenerate Listening demo WAVs on Windows via `System.Speech`.

## Layout

```
src/ielts_coach/
  api/routes/      health, learners, passages, questions, score, vocab, listening, writing, speaking
  rag/             chunking, embedding, store, retriever, vocab_store
  generation/      prompts, question_gen, rubric, openai_compat, llm_factory
  evaluation/      retrieval, bm25, writing, asr
  scoring/         deterministic rules for Reading / Listening / Vocab
  writing/         essay grader (rubric validation, band arithmetic)
  speaking/        ASR (faster-whisper), fluency metrics, transcript grader
  db/              SQLAlchemy models, repository, session + seeding
  scripts/         validate_data, ingest, ingest_vocab, preflight, eval_retrieval,
                   eval_writing, eval_stability, eval_asr, report_wordcount,
                   make_listening_audio.ps1
ui/                Streamlit app (app.py + views/), talks to the API only (IELTS_API_URL)
data/raw/          passages/, listening/, audio/, writing/, speaking/, vocab/
tests/             unit/, integration/, fixtures/, fakes.py
docs/              SPEC, ROADMAP, DATA_SOURCES, LEARNING, DEMO, MARKING_MAP, TEAM_PLAN, REPORT
```

## Known limits

- Writing and Speaking bands are AI estimates for practice, not official IELTS scores; they have
  not been validated against examiner-rated samples.
- Pronunciation is not scored; the Speaking band averages three criteria only.
- ASR errors change the transcript and therefore the feedback; Whisper tends to drop filler words,
  so `filler_count` under-counts.
- The content set is small (8 passages, 3 listening items), which is enough for a demo, not for a course.
