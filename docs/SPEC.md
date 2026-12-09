# IELTS Coach AI — Project Spec (v2)

Single source of truth for scope, contracts, and phases. Any change to §5–§9 and §13–§14 needs an issue and the leader's approval before code changes.

> **Status: v2 draft.** It takes effect when this PR is merged (merge = leader approval). Until then v1 (Reading + Vocab only) applies.
> **Section numbers of v1 are kept** (§1–§12) so references in code such as `docs/SPEC.md §10 rule 7` stay valid. New material lives in §6.3–§6.8, §7 (extended), and the new §13–§14.

## Changelog

| Version | Date | Change |
|---|---|---|
| v1 | 2026-10 | MVP: Reading + Vocabulary |
| v2 | 2026-11-16 (draft) | All four skills; crawled data from allow-listed licences; LLM rubric grading for Writing/Speaking; 3-person team; Speaking limited to Parts 1–2; 4-week plan |

---

## 1. Project Context

**Product**: IELTS Coach AI — an AI coaching system for IELTS learners.
**Long-term vision**: 4 skill modules (Reading, Listening, Writing, Speaking) sharing one knowledge layer and one Learner Profile, with a coach layer that tracks recurring errors and adapts practice.
**This build (v2)**: **Reading, Listening, Writing, Speaking + Vocabulary**, each as the thinnest working vertical slice (see §2), delivered per the weekly milestones in §11.

**Team**: 3 students. Roles are labels, not names; directory ownership avoids merge conflicts. Each owner also builds the Streamlit pages and the tests for their own skills; there is no separate UI role.

| Role | Owns | Directories |
|---|---|---|
| A — Leader | RAG core (`chunk_passage`, `retrieve`), Reading/Vocab/Listening backend, progress, SPEC, review, integration, report, slides, demo | `rag/`, `scoring/`, `docs/`, `api/routes/{passages,questions,score,vocab,listening,learners}.py`; UI pages: Listening, Progress |
| B — Data & content | Crawler, cleaning, labelling, data QA, Listening audio, Speaking/Writing prompts, Vocab growth, README | `crawler/`, `data/`, `scripts/`; UI: shared skeleton, Reading and Vocab pages |
| C — Backend/AI | Writing and Speaking (backend and pages), schemas and DB tables | `generation/`, `writing/`, `speaking/`, `db/`, `schemas.py`, `api/routes/{writing,speaking}.py`; UI pages: Writing, Speaking |

Changes to `schemas.py` and `db/` need A's review because every role depends on them. Code must be easy for teammates to read and extend.

**Core principles**
1. **Anything with a ground-truth answer is scored by deterministic rules, NEVER by an LLM** (Reading, Listening, Vocab). The LLM only *generates* questions and *explains* answers.
2. **Writing and Speaking have no ground truth.** They are graded by an LLM against a fixed rubric (§14), and the result is always labelled an **estimate**. Arithmetic (word counts, band averaging, rounding, timing metrics) is done in code, never by the LLM.
3. **Never present an LLM band as an official IELTS score.**

---

## 2. Scope (v2)

### In scope
1. **Reading**: ingest passages (JSON) → chunk → embed → ChromaDB; retrieve by topic / difficulty / free-text query; LLM-generated questions (`true_false_notgiven`, `matching_heading`, `fill_blank`, `multiple_choice`) with stored answers; rule-based scoring.
2. **Vocabulary**: collocations/definitions from the knowledge base; multiple-choice quiz.
3. **Listening**: audio + transcript items; questions generated **offline** from the transcript and human-reviewed (`fill_blank`, `multiple_choice`); rule-based scoring (same rules as Reading).
4. **Writing (Task 2)**: prompt → learner essay → rubric-based LLM feedback with four criteria and an estimated band.
5. **Speaking (Parts 1–2; Part 3 is a stretch goal)**: prompt → audio recording → ASR transcript → timing metrics + rubric-based LLM feedback on three criteria. **Pronunciation is not scored.**
6. **Data acquisition**: a crawler that builds the corpus from allow-listed, reusable sources (§13).
7. Log attempts and errors per learner in SQLite; progress across modules.
8. Streamlit demo UI with one page per skill + progress.

### Minimum viable slice per skill ("done" for this build)

| Skill | Done when |
|---|---|
| Reading | pick topic → read passage → answer → rule-scored result + explanation |
| Vocab | quiz by topic/band → scored result + explanation |
| Listening | play audio → answer questions → rule-scored result; transcript shown after submit |
| Writing | choose Task 2 prompt → write with word count + timer → feedback with 4 criteria + estimated band + history |
| Speaking | choose Part 1/2 prompt → record → transcript + metrics + feedback with 3 criteria + history |

### Out of scope
- Writing Task 1 (charts) — stretch goal only, first thing cut.
- Speaking Part 3 — stretch goal; the data contract keeps room for it (§6.5) but v2 does not require it.
- Pronunciation scoring, accent/phoneme analysis.
- Auth, payments, multi-tenant, cloud deploy, fine-tuning.
- Any LLM-based grading of Reading, Listening or Vocab answers.
- Reproducing copyrighted IELTS material or crawling sources outside the allow-list (§13).

---

## 3. Tech Stack (fixed — discuss before substituting)

| Layer | Choice |
|---|---|
| Language | Python 3.11+ |
| Package mgmt | `uv` (fallback: `pip` + `requirements.txt`) |
| Vector DB | ChromaDB (persistent client, local dir `./data/chroma`) |
| Embeddings | `sentence-transformers` `all-MiniLM-L6-v2` (local) |
| LLM | Anthropic API via `anthropic` SDK; model name read from env `LLM_MODEL` |
| ASR (new) | `faster-whisper`, CPU, `int8`; model name from env `ASR_MODEL` (start with a small model; choose by measured speed in W3) |
| Crawler (new, **confirm in W1 spike**) | `httpx` (already a dependency) + `trafilatura` for main-text extraction; prefer official APIs (e.g. MediaWiki API) over HTML scraping |
| Backend | FastAPI + Pydantic v2 + Uvicorn |
| Relational DB | SQLite via SQLAlchemy 2.0 (`create_all`; see §6.8 for schema changes) |
| Frontend | Streamlit (audio recording via `st.audio_input`; **verify the installed version supports it in W1**) |
| Tests | pytest (+ `httpx` TestClient for API) |
| Lint/format | ruff (lint + format), mypy (non-strict) |
| Config | `.env` + `pydantic-settings`; ship `.env.example`, never commit secrets |

Items marked "new" are not yet in `pyproject.toml`; add them in the PR that first uses them, with the lock file regenerated (`uv lock`) because CI runs `uv sync --locked`.

---

## 4. Repository Structure

```
ielts-coach-ai/
├── README.md
├── pyproject.toml
├── .env.example
├── docs/                      # SPEC.md, ROADMAP.md, DATA_SOURCES.md, LEARNING.md
├── data/
│   ├── staging/               # crawler output awaiting human review (gitignored)
│   ├── raw/passages/          # approved Reading passages (schema §6.1)
│   ├── raw/vocab/             # JSON vocab entries (§6.2)
│   ├── raw/listening/         # Listening item metadata + transcript + questions (§6.3)
│   ├── raw/audio/             # audio files (gitignored; see §13.4)
│   ├── raw/writing/           # Writing prompts (§6.4)
│   ├── raw/speaking/          # Speaking prompts (§6.5)
│   ├── cache/                 # raw HTTP cache for the crawler (gitignored)
│   └── chroma/                # gitignored
├── src/ielts_coach/
│   ├── config.py
│   ├── schemas.py             # Pydantic models mirroring §6
│   ├── rag/                   # chunking.py + retriever.py (owner: leader), embedding.py, store.py, vocab_store.py
│   ├── crawler/               # base fetcher, source adapters, cleaning, labelling, staging writer (§13)
│   ├── generation/            # prompts.py, question_gen.py
│   ├── scoring/
│   │   └── rules.py           # deterministic scoring (§8)
│   ├── writing/               # rubric prompt, grader, band math (§14)
│   ├── speaking/              # ASR wrapper, metrics, rubric prompt, grader (§14)
│   ├── db/                    # models.py, repository.py, session.py
│   ├── api/
│   │   ├── main.py
│   │   └── routes/{passages,questions,score,vocab,health,learners,listening,writing,speaking}.py
│   └── scripts/               # ingest.py, ingest_vocab.py, ingest_listening.py, ingest_prompts.py, validate_data.py, crawl.py
├── ui/                        # Streamlit app (calls the API only)
└── tests/
    ├── unit/
    ├── integration/
    └── fixtures/              # sample passages / listening items / prompts
```

---

## 5. RAG Core Interfaces (owner: leader)

Unchanged from v1.

| File | Function(s) | What the tests verify |
|---|---|---|
| `rag/chunking.py` | `chunk_passage(text: str, passage_id: str, min_words: int = 50, max_words: int = 250, overlap_words: int = 20) -> list[Chunk]` | never splits mid-sentence; short paragraphs merged; long ones split with overlap; every chunk has `passage_id`, `chunk_index`, `text`, `word_count`; concatenation (minus overlaps) covers the full text |
| `rag/retriever.py` | `retrieve(query: str, k: int = 3, filters: dict \| None = None, min_score: float \| None = None, *, store: ChunkStore) -> list[RetrievedChunk]` | returns ≤ k results sorted by score desc; respects topic/difficulty filters; drops results below `min_score`; empty query raises `ValueError`; no-match returns `[]` not error |

Concept notes and reading links: `docs/LEARNING.md`.

Code that depends on these functions is written against the interface above. Integration tests that need the real implementation are marked `@pytest.mark.needs_rag_core` and are excluded from CI until both functions land.

**v2 simplification:** only Reading passages (and Vocab) use RAG. Listening items, Writing prompts and Speaking prompts are selected by SQL filter (`topic`, `difficulty`, `task`/`part`), not retrieved by similarity.

---

## 6. Data Contracts

All files are validated with Pydantic at ingest time; invalid files are reported clearly (file + field) and skipped. Dates are ISO `YYYY-MM-DD`; timestamps are UTC ISO 8601.

Shared enums: `topic` = `environment | technology | health | education | society | science | history`; `difficulty` = `band_5_6 | band_6_7 | band_7_8`.

### 6.1 Passage (`data/raw/passages/*.json`)
```json
{
  "passage_id": "p_001",
  "title": "string",
  "topic": "environment | technology | health | education | society | science | history",
  "difficulty": "band_5_6 | band_6_7 | band_7_8",
  "source": "string (required: origin note)",
  "license": "original | public-domain | CC0-1.0 | CC-BY-4.0 | CC-BY-2.5 | CC-BY-SA-4.0",
  "source_url": "string | null (required unless license is 'original')",
  "retrieved_at": "YYYY-MM-DD | null (required for crawled content)",
  "attribution": "string | null (required for CC-BY / CC-BY-SA)",
  "text": "string (paragraphs separated by \\n\\n)",
  "questions": [
    {
      "question_id": "p_001_q01",
      "type": "true_false_notgiven | matching_heading | fill_blank | multiple_choice",
      "question_text": "string",
      "options": ["string"],
      "correct_answer": "string",
      "accepted_variants": ["string"],
      "explanation": "string",
      "skill_tag": "detail | main_idea | inference | vocabulary",
      "evidence": "string | null (optional)"
    }
  ]
}
```
- `multiple_choice` (new): `options` are labelled (`"A. text"`), `correct_answer` is the label; it is scored exactly like `matching_heading` (§8).
- `license` must be on the allow-list in `schemas.ALLOWED_LICENSES` (initially the values above). Licences with NonCommercial (`NC`) or NoDerivatives (`ND`) terms are never allowed. Adding a licence needs leader approval.
- The 3 existing fixtures get `"license": "original"`, `"source_url": null` in the same PR that adds the fields.

### 6.2 Vocab entry (`data/raw/vocab/*.json`)
```json
{
  "vocab_id": "v_001",
  "headword": "string",
  "part_of_speech": "string",
  "definition": "string",
  "collocations": ["string"],
  "example": "string",
  "topic": "string",
  "band_level": "band_5_6 | band_6_7 | band_7_8"
}
```
Unchanged. Vocabulary derived from the crawled corpus must use an original `definition` and `example` (no copied dictionary text).

### 6.3 Listening item (`data/raw/listening/*.json`)
```json
{
  "listening_id": "l_001",
  "title": "string",
  "topic": "environment | technology | ...",
  "difficulty": "band_5_6 | band_6_7 | band_7_8",
  "source": "string",
  "license": "original | public-domain | CC0-1.0 | CC-BY-4.0 | CC-BY-2.5 | CC-BY-SA-4.0",
  "source_url": "string | null",
  "retrieved_at": "YYYY-MM-DD | null",
  "attribution": "string | null",
  "audio_file": "l_001.mp3 (relative to data/raw/audio/)",
  "audio_sha256": "hex string",
  "duration_seconds": 215,
  "transcript": "string",
  "questions": [ "same Question object as §6.1; type is fill_blank or multiple_choice; evidence is quoted verbatim from the transcript" ]
}
```
- `question_id` starts with `<listening_id>_q` (e.g. `l_001_q03`), so the existing `passage_id_of` helper works unchanged.
- The **transcript is never sent before the learner submits** (it contains the answers).
- Audio length target: 2–6 minutes per item.

### 6.4 Writing prompt (`data/raw/writing/*.json`)
```json
{
  "prompt_id": "w_001",
  "task": "task_2",
  "topic": "environment | technology | ...",
  "prompt_text": "string",
  "min_words": 250,
  "time_limit_minutes": 40,
  "source": "string",
  "license": "original"
}
```
Writing prompts are team-written (`license: original`) so they carry no third-party terms. `task_1` is reserved and not implemented in v2.

### 6.5 Speaking prompt (`data/raw/speaking/*.json`)
```json
{
  "prompt_id": "s_001",
  "part": 1,
  "topic": "string (everyday topics are allowed here, e.g. hometown)",
  "prompt_text": "string",
  "cue_points": ["string (Part 2 only)"],
  "prep_seconds": 0,
  "max_speak_seconds": 45,
  "source": "string",
  "license": "original"
}
```
Part 2 uses `prep_seconds = 60`, `max_speak_seconds = 120`; Part 1 `45`. `part` is `1` or `2` in v2; `3` (suggested `max_speak_seconds = 90`) is reserved for the stretch goal. These are app limits, not official IELTS rules.

### 6.6 Writing feedback (API response, stored in `writing_submissions`)
```json
{
  "submission_id": 12,
  "word_count": 263,
  "under_length": false,
  "criteria": {
    "task_response":              { "band": 6.5, "comment": "string", "quotes": ["verbatim from essay"] },
    "coherence_cohesion":         { "band": 6.0, "comment": "string", "quotes": [] },
    "lexical_resource":           { "band": 6.5, "comment": "string", "quotes": [] },
    "grammatical_range_accuracy": { "band": 6.0, "comment": "string", "quotes": [] }
  },
  "overall_band": 6.5,
  "strengths": ["string"],
  "improvements": ["string"],
  "is_estimate": true,
  "rubric_version": "WRITING_RUBRIC_V1",
  "model": "value of LLM_MODEL"
}
```
`word_count`, `under_length` and `overall_band` are computed by code (§14).

### 6.7 Speaking feedback (API response, stored in `speaking_attempts`)
```json
{
  "attempt_id": 7,
  "transcript": "string",
  "metrics": {
    "duration_seconds": 61.4,
    "word_count": 132,
    "words_per_minute": 129.0,
    "pause_count": 6,
    "longest_pause_seconds": 1.8,
    "filler_count": 2,
    "filler_ratio": 0.015,
    "type_token_ratio": 0.58
  },
  "criteria": {
    "fluency_coherence":          { "band": 6.0, "comment": "string", "quotes": ["verbatim from transcript"] },
    "lexical_resource":           { "band": 6.0, "comment": "string", "quotes": [] },
    "grammatical_range_accuracy": { "band": 6.0, "comment": "string", "quotes": [] }
  },
  "pronunciation": null,
  "overall_band": 6.0,
  "is_estimate": true,
  "is_partial": true,
  "asr_model": "value of ASR_MODEL",
  "rubric_version": "SPEAKING_RUBRIC_V1"
}
```
`pronunciation` is always `null` in v2; `is_partial` is `true` because the overall band averages only the three scored criteria.

### 6.8 SQLite tables
Existing: `learners`, `passages`, `attempts`, `error_log`, `generated_questions` as in v1.

Changes and additions:
- `passages`: add columns `license`, `source_url`, `retrieved_at`, `attribution`.
- `attempts.module` values: `reading | vocab | listening` (rule-scored modules only). `question_id` lookup (`find_question`) searches `passages`, `listening_items`, `generated_questions`.
- `listening_items(listening_id PK, title, topic, difficulty, source, license, source_url, retrieved_at, attribution, audio_file, audio_sha256, duration_seconds, transcript, questions JSON)`
- `writing_prompts(prompt_id PK, task, topic, prompt_text, min_words, time_limit_minutes, source, license)`
- `writing_submissions(id, learner_id, prompt_id, essay_text, word_count, rubric_version, model, criteria JSON, overall_band, strengths JSON, improvements JSON, created_at)`
- `speaking_prompts(prompt_id PK, part, topic, prompt_text, cue_points JSON, prep_seconds, max_speak_seconds, source, license)`
- `speaking_attempts(id, learner_id, prompt_id, transcript, metrics JSON, criteria JSON, overall_band, asr_model, rubric_version, created_at)`

`error_type` values stay: `wrong_answer`, `not_given_confusion`, `spelling`, `word_limit_exceeded`.

Schema changes: `create_all` adds new tables automatically but **does not alter existing tables**. Adding columns to `passages` means recreating the dev SQLite file and re-running the idempotent ingest scripts. There is no migration tool in v2; attempts in a dev database are disposable.

**Privacy:** speaking audio is personal data. By default the uploaded audio is deleted after transcription; only the transcript and metrics are kept. Keeping audio requires an explicit env flag (`KEEP_AUDIO=1`) and is for debugging only.

---

## 7. API Contract

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | liveness + Chroma/SQLite connectivity |
| POST | `/learners` | create a learner profile |
| GET | `/passages?topic=&difficulty=` | list passages (metadata only) |
| POST | `/passages/search` | `{query, k, filters}` → retrieved chunks |
| POST | `/questions/generate` | `{passage_id, n, types}` → LLM-generated Reading questions (validated, with correct answers) |
| POST | `/score` | `{learner_id, question_id, user_answer, module}` with `module ∈ reading \| vocab \| listening` → `{is_correct, correct_answer, explanation, error_type}`; writes to DB. Looks up the question in passages, listening items, then `generated_questions` |
| GET | `/learners/{id}/progress` | rule-scored modules: accuracy by `skill_tag` and question type, per module. Writing/Speaking: list of `{created_at, overall_band}` for the band trend |
| POST | `/vocab/quiz` | `{topic, band_level, n}` → multiple-choice vocab items; scored via `/score` with `module="vocab"` |
| GET | `/listening/items?topic=&difficulty=` | list items (metadata only, no transcript, no answers) |
| GET | `/listening/items/{id}` | item metadata + **public questions** (no `correct_answer`, `accepted_variants`, `explanation`, `evidence`) |
| GET | `/listening/items/{id}/audio` | streams the audio file; the path comes only from the database record and must resolve inside `data/raw/audio/` (no path traversal) |
| GET | `/listening/items/{id}/transcript?learner_id=` | transcript; only after the learner has at least one attempt on this item |
| GET | `/writing/prompts?task=&topic=` | list Writing prompts |
| POST | `/writing/submit` | `{learner_id, prompt_id, essay_text}` → Writing feedback (§6.6) |
| GET | `/learners/{id}/writing` | the learner's past submissions, newest first |
| GET | `/speaking/prompts?part=&topic=` | list Speaking prompts |
| POST | `/speaking/submit` | `multipart/form-data`: `learner_id`, `prompt_id`, `audio` (file) → Speaking feedback (§6.7) |
| GET | `/learners/{id}/speaking` | the learner's past attempts, newest first |

All request/response bodies are Pydantic models. Errors return `{detail, code}` with the correct HTTP status. New error codes:

| Code | HTTP | When |
|---|---|---|
| `llm_invalid_output` | 502 | rubric JSON still invalid after one retry (same rule as §9) |
| `llm_upstream_error` | 502 | the LLM API request itself failed (network, authentication, rate limit, timeout); `detail` is generic and the provider's message goes to the server log |
| `essay_too_short` / `essay_too_long` | 422 | fewer than 30 words / more than 1000 words |
| `unsupported_audio_type` | 415 | not `wav`, `mp3`, `m4a`, `webm` or `ogg` |
| `audio_too_large` | 413 | file larger than 10 MB, or longer than `max_speak_seconds` + 15 s |
| `asr_failed` | 502 | transcription raised or returned no speech |

Public question views (used for Listening, and recommended for Reading) must never contain the answer key.

---

## 8. Rule-based Scoring (`scoring/rules.py`)

Applies to Reading, Listening and Vocab. Unchanged from v1 except `multiple_choice`.

- Normalize: lowercase, trim, collapse whitespace, strip all trailing `. , ; : ! ?` (then trim again). Apply it to **both** the learner's answer and the stored key.
- `true_false_notgiven`: accept `true/t`, `false/f`, `not given/ng`. Any mismatch where either the answer or the key is Not Given → `error_type = not_given_confusion`. Empty or unrecognised answers are always `wrong_answer`, even when the key is Not Given.
- `fill_blank`: match `correct_answer` or any `accepted_variants`; enforce the word limit stated in the question ("NO MORE THAN TWO WORDS") → `word_limit_exceeded`; Levenshtein distance ≤ 1 on a single word → incorrect with `error_type = spelling` (IELTS penalizes spelling).
- `matching_heading` and `multiple_choice`: exact match on the option label (roman numerals or letters, case-insensitive).
- 100% unit-test coverage on this module, table-driven tests (verified 100% on 2026-11-16 before v2).

---

## 9. LLM Question Generation

- Prompt templates live in `generation/prompts.py`, versioned (current: `QUESTION_GEN_V2`, which adds `multiple_choice`).
- Ask the model for **JSON only**; strip code fences; validate with Pydantic; on failure retry once with the validation error appended; on second failure return HTTP 502 with details.
- Every generated question includes `correct_answer`, `explanation`, and the **evidence sentence** quoted from the source text. Reject any question whose evidence sentence is not found verbatim in the source text (anti-hallucination check). For Not Given answers, evidence must be `null`.
- Cache generated questions in SQLite keyed by `(passage_id, prompt_version)` to avoid repeat API cost. New questions are appended, never replaced, and get their `question_id` when stored (`_q50` upwards, unique per passage), so an id already shown to a learner keeps its answer key.
- Mock the LLM in all tests (no network in CI).
- **Listening (v2):** the same generator runs **offline** in the crawl pipeline with the transcript as the source text and types limited to `fill_blank` / `multiple_choice`. A human reviews every Listening question set against the audio before it is moved to `data/raw/listening/` (the transcript can differ from what is actually spoken, and the generator never hears the audio).

---

## 10. Team Rules

1. **Plan first.** Open an issue with a short plan (files, tests, risks) before each task. Contract changes (§5–§9, §13–§14) need leader approval.
2. **Small PRs.** One logical change per commit, PRs under ~300 lines. Conventional commits (`feat:`, `fix:`, `test:`, `docs:`, `chore:`). Rebase on `main` daily.
3. **Tests with every change.** `ruff check`, `ruff format --check`, `mypy src`, and `pytest -m "not needs_rag_core"` pass before requesting review. Adding a dependency means regenerating `uv.lock` in the same PR.
4. **No silent scope creep.** Anything outside §2 goes to an issue labelled `suggestion`; don't build it in the same PR. If the schedule slips, cut in the order given in `docs/ROADMAP.md`.
5. **No secrets** in code, logs, or commits. Read keys from env only. Each developer uses their own API key.
6. **Readable code.** Docstrings on every public function; comments explain *why*, not *what*. Prefer a clear loop over a clever one-liner.
7. **Data licensing.** Never scrape or reproduce copyrighted IELTS books or tests, or any source whose licence does not allow reuse. Content must be **original (self-written) or from a source on the allow-list in `docs/DATA_SOURCES.md`**, with `source`, `license` and, where required, `attribution` filled in (§6.1, §13).
8. **Be honest.** If a test is skipped, flaky, or a requirement isn't met, say so in the PR description. Report only measured numbers.
9. **Crawl politely.** Follow §13: robots.txt, rate limits, identifiable User-Agent, official APIs first.
10. **Label estimates.** Every LLM-derived Writing/Speaking result shows it is an estimate (`is_estimate: true` in the API, visible in the UI).

---

## 11. Phases & Acceptance Criteria

Each phase or week ends with a short report in its milestone: what was built, how to verify, test results, open issues.

### Foundation (v1 phases)

| Phase | Status |
|---|---|
| 0 — Bootstrap | ✅ done |
| 1 — Schemas & Data | ✅ done |
| 2 — RAG layer | in progress: `embedding.py`, `store.py`, `scripts/ingest.py` done; `chunking.py` + `retriever.py` per §5 (leader). ✅ when ingest runs end-to-end and all `needs_rag_core` tests pass |
| 3 — Scoring & DB | ✅ done (scoring module at 100% coverage, verified 2026-11-16) |
| 4 — Question generation | ✅ done (a hallucinated mock response is rejected by the evidence check; tests present and passing) |
| 5 — Vocab | ✅ done (ingest into its own collection, `/vocab/quiz`; tests passing) |

### v2 weekly milestones (updated 7 Dec 2026: submission before 23:00 on Fri 18 Dec, presentation Mon 21 Dec)

**Week 1 (16–22 Nov) — Foundations and contracts**
- A: merge pending PRs; finish `chunk_passage`, then `retrieve`; this SPEC merged **by Wed 18 Nov**; milestones + issues created.
- B: crawler skeleton (robots, rate limit, cache, licence field), `docs/DATA_SOURCES.md` sign-offs, first sources (Wikipedia API + VOA Learning English, see `docs/DATA_SOURCES.md`); Streamlit skeleton with 5 pages; Reading flow calling the API.
- C: schemas + tables for Writing/Listening/Speaking (A reviews); `WRITING_RUBRIC_V1`; `POST /writing/submit` with a mocked LLM.
- ✅ **Gate (re-dated on 25 Nov to the catch-up gate, Sun 29 Nov; the team Google Doc is the source of truth for deadlines):** CI green; SPEC v2 merged; RAG core tests green; ≥ 30 cleaned documents each with `source` + `license`; UI shows the Reading flow.

**Week 2 (23–29 Nov) — Data at scale, Writing, Listening core**
- A: ingest real data; `/passages/search` real; Listening backend (ingest, `/listening/...`, scoring) on top of C's tables.
- B: Reading candidates + Listening audio/transcripts; generate questions with the evidence check; team reviews by hand; Reading + Vocab pages complete.
- C: Writing end-to-end with history; Writing page (textarea, word count, timer, feedback view).
- ✅ **Gate (merged into the feature freeze, Sun 6 Dec):** Reading + Vocab + Writing demo from the UI; ≥ 40 passages ingested, ≥ 20 reviewed by hand; Listening backend returns audio + public questions.

**Week 3 (30 Nov–6 Dec) — Speaking, Listening UI, progress**
- A: Listening page (audio player); `/learners/{id}/progress` across modules + Progress page; review.
- B: gap-filling crawl for under-represented topics; ≥ 15 Speaking prompts (self-written, Parts 1–2) and ≥ 10 Writing prompts; Vocab growth to ≥ 50.
- C: Speaking (`/speaking/submit`: ASR, metrics, rubric) and Speaking page (recorder, Part 2 timers).
- ✅ **Gate (Sun 6 Dec) = FEATURE FREEZE:** every skill has a working UI flow; from here only fixes. If a skill is behind, cut in this order (Writing Task 1, coaching, Speaking Part 3, extra Listening types, UI polish) instead of slipping the freeze.

**Week 4 (7–13 Dec) — Integration, evaluation, hardening**
- A: merge PR #21 by Wed 9 Dec; 20-query retrieval eval set with real numbers (optional: tune chunk size/overlap).
- B: data cleanup, final licence check, source table for the report; README that runs from zero in < 15 minutes.
- C: Writing and ASR sanity checks (§14); structured logging, friendly errors.
- All: run all five skills for real and fix bugs, 10–13 Dec (bug bash on Thu 10 Dec).
- ✅ **Gate (Sun 13 Dec) = CODE FREEZE.**

**Week 5 (14–21 Dec) — Report, submission, presentation**
- A: report draft of every section (P1–P5) by Mon 14 Dec (architecture diagram in Mermaid, limits, evaluation); final results and slides by Wed 16 Dec; demo script; backup demo video.
- All: submit on Thu 17 Dec (hard deadline before 23:00 on Fri 18 Dec, no late window); two demo rehearsals 19–20 Dec.
- ✅ **Gate:** presentation and demo on Mon 21 Dec.

---

## 12. Definition of Done (v2)

- A learner can: create a profile → complete at least one flow in **each** of Reading, Vocab, Listening, Writing and Speaking → see progress (accuracy for rule-scored modules, band trend for Writing/Speaking).
- Data targets (adjust by leader decision): Reading ≥ 40 passages ingested, ≥ 20 reviewed by hand; Listening ≥ 4 reviewed items; Writing ≥ 10 prompts; Speaking ≥ 15 prompts (Parts 1–2); Vocab ≥ 50 entries (lowered on 25 Nov 2026).
- Every content item has `source` and an allow-listed `license`; `docs/DATA_SOURCES.md` is complete.
- All non-`needs_rag_core` tests green; lint + type checks clean; LLM and ASR mocked in CI.
- Retrieval eval reported with real numbers (hit@3, MRR on 20 hand-written queries). Writing/Speaking checks reported honestly, including when no human-rated reference data was available (§14).
- README lets a new teammate run the project from zero in under 15 minutes.

---

## 13. Data Acquisition (Crawler)

**Goal:** build the corpus ourselves from sources we are allowed to reuse, with a licence trail for every item.

### 13.1 Source allow-list
`docs/DATA_SOURCES.md` lists every permitted source with: name, base URL, licence and licence URL, required attribution text, how it is fetched (API / HTML / RSS), who verified the terms and on what date. **A source not in that file must not be crawled.** Adding a source is a PR reviewed by the leader after someone has read the site's terms and `robots.txt`.

Sources approved so far, with the terms read on 2026-11-16 (summaries; each source still needs a human sign-off in `docs/DATA_SOURCES.md` before its adapter is written): Wikipedia (CC BY-SA 4.0), Wikinews (CC BY 4.0 / CC BY 2.5), VOA Learning English (public domain for VOA-produced items, agency and third-party material excluded), and team-written or team-recorded material. Candidates still to verify: Simple English Wikipedia, PLOS journals, NASA text. **Not allowed:** OpenStax (CC BY-NC-SA 4.0, NonCommercial), TED (CC BY-NC-ND 4.0), IELTS or Cambridge/British Council/IDP material, commercial news sites, anything whose terms forbid automated access. Earlier drafts listed OpenStax as CC BY; that was wrong. The leader decided on 2026-11-25 that NonCommercial sources stay excluded, also for the coursework demo (`docs/DATA_SOURCES.md` §8).

*This is engineering guidance, not legal advice.* If the corpus is ever redistributed beyond the course demo, get the licence terms (especially ShareAlike) checked.

### 13.2 Politeness rules
- Respect `robots.txt`; skip disallowed paths.
- Rate limit: at least 1 second between requests per host (configurable, never lower without leader approval).
- Identify the crawler with a descriptive User-Agent such as `ielts-coach-ai-crawler/0.1 (<team-contact>) httpx/<version>`. Wikimedia requires contact information and may block clients without it, so `<team-contact>` is a **team-owned** address or page; never an individual's personal details.
- Cache every response under `data/cache/` so a re-run does not hit the site again.
- Prefer official APIs and bulk dumps over HTML scraping.

### 13.3 Pipeline
```
fetch → clean → deduplicate → licence check → label (topic, difficulty)
      → generate questions (§9, evidence check) → write to data/staging/
      → human review (PR) → data/raw/… → validate_data → ingest
```
- **Clean:** main text only; no navigation, footers, tables or image captions; normalise whitespace.
- **Deduplicate:** by normalised-text hash plus near-duplicate check; keep the oldest.
- **Licence check:** the adapter must set `license`, `source_url`, `retrieved_at`, and `attribution` where required; items missing them are rejected.
- **Label:** `difficulty` combines readability/word-frequency features with an LLM judgement. **Its accuracy is unverified**: the W2 gate includes hand-checking ~20 items against a teammate's judgement and recording the agreement honestly.
- **Staging → raw:** nothing enters `data/raw/` without a human reviewing it in a PR. Each teammate reviews at least 10 items per week during W2–W3. Reviewers check: text is clean, licence/attribution correct, questions answerable from the text, evidence verbatim.

### 13.4 Audio rule
Audio files are **not committed** to git. `data/raw/audio/` is gitignored; each Listening JSON stores `audio_sha256`, and `scripts/ingest_listening.py` verifies the hash. A source URL (or an instruction for team-recorded files) lets any teammate fetch the same audio. Preferred audio: allow-listed source audio, otherwise team recordings. Local TTS is a fallback only after its model licence is verified; do not use unofficial online TTS endpoints.

**Exception (leader decision, 2026-12-06):** the three Listening demo recordings `data/raw/audio/l_001.wav`, `l_002.wav` and `l_003.wav` (about 9 MB in total) may be committed. They are synthesised from team-written scripts with the Windows speech synthesizer, which only runs on Windows, so other machines cannot regenerate them. Conditions: each Listening JSON keeps `audio_sha256`; the script and steps that regenerate the audio are in the repo; the licence of the voice is recorded in `docs/DATA_SOURCES.md` (not verified yet); no other audio, such as learner recordings or crawled MP3s, is ever committed. `.gitignore` enforces this by ignoring everything in `data/raw/audio/` except these three files.

---

## 14. LLM Rubric Grading (Writing & Speaking)

This section is the deliberate exception to "LLM never scores" (§1): it applies **only** to Writing and Speaking, where no deterministic answer key exists.

### 14.1 Rules shared by both skills
- Prompts are versioned constants (`WRITING_RUBRIC_V1`, `SPEAKING_RUBRIC_V1`) and recorded with each result.
- **Untrusted input:** the essay or transcript is learner-controlled text. It goes into the prompt inside clear delimiters, the system prompt says it is data and must not be obeyed, and the model must return JSON only. A band outside `0–9`, not in steps of `0.5`, or a missing criterion makes the output invalid.
- Output is validated with Pydantic; on failure retry once with the validation error appended; on second failure return `502 llm_invalid_output` (same pattern as §9).
- **Quotes must be verbatim:** every string in `quotes` must appear in the essay/transcript (whitespace-normalised); otherwise that output is invalid.
- Use temperature 0 for grading. `RUBRIC_SAMPLES` (env, default 1) can raise the number of independent LLM calls; criterion bands are then the **median** across samples. More samples cost proportionally more.
- **Code, not the LLM, computes:** word count, `under_length`, speaking metrics, the overall band and its rounding.
- Results are labelled estimates (`is_estimate: true`). The UI says so next to the band.
- Tests mock the LLM; no network in CI.

### 14.2 Band arithmetic
- Each criterion band ∈ {0, 0.5, 1, …, 9}.
- `overall_band` = arithmetic mean of the criteria, rounded to the nearest 0.5 with **half-up** ties at the quarter points: `x.25 → x.5`, `x.75 → (x+1).0`. Implement as `floor(mean × 2 + 0.5) / 2`, **not** Python's `round()` (banker's rounding gives different answers). Table-driven unit tests cover the boundaries.

### 14.3 Writing (Task 2)
- Criteria: `task_response`, `coherence_cohesion`, `lexical_resource`, `grammatical_range_accuracy`.
- `under_length` = `word_count < min_words`. It is passed to the model and returned to the learner. v2 applies **no hard band cap** for under-length because the exact official penalty is not something this project can verify.
- Output also contains 1–3 `strengths` and 1–3 `improvements`.

### 14.4 Speaking
- Pipeline: upload → validate type/size/length → `faster-whisper` with word timestamps, language forced to English → metrics → rubric LLM on the transcript + metrics → feedback.
- Metrics (all computed in code): duration, word count, words per minute, pauses (gaps between consecutive words ≥ `PAUSE_THRESHOLD_SECONDS`, default 0.5), longest pause, filler words (`um`, `uh`, `er`, `erm`, `hmm`), type-token ratio.
- Criteria scored: `fluency_coherence`, `lexical_resource`, `grammatical_range_accuracy`. **Pronunciation is not scored** (`pronunciation: null`, `is_partial: true`).
- Known limits to state in the report: ASR errors change the transcript and therefore the grammar/lexis feedback; Whisper-style models tend to drop fillers, so `filler_count` probably under-counts; metrics from a short recording are noisy.

### 14.5 Evaluation (week 4, report only measured numbers)
- **Writing:** if ≥ 10 essays with a human-assigned band can be obtained under a usable licence (or rated by teachers/teammates), report mean absolute error and the share within ±0.5 band. If no reference data exists, say so explicitly; do not report an accuracy.
- **Speaking/ASR:** transcribe a few recordings with known transcripts and report word error rate on that small sample, with the sample size.
- **Stability:** grade the same essay several times and report the spread of the overall band.
- These checks are sanity checks, not a validation of the grader. The report must say that.
