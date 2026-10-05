# IELTS Coach AI — Project Spec

Single source of truth for scope, contracts, and phases. Any change to §5–§8 needs an issue and the leader's approval before code changes.

---

## 1. Project Context

**Product**: IELTS Coach AI — an AI coaching system for IELTS learners.
**Long-term vision**: 4 skill modules (Reading, Listening, Writing, Speaking) sharing one knowledge layer (RAG) and one Learner Profile, with a coach layer that tracks recurring errors and adapts practice.
**This build (MVP)**: **Reading + Vocabulary only.**

**Team**: 3 students. The leader owns the RAG core; the other two own backend (scoring, DB, API) and data + UI/testing. Code must be easy for teammates to read and extend.

**Core principle**: Anything with a ground-truth answer is scored by deterministic rules, NEVER by an LLM. The LLM is used only to *generate* questions and *explain* answers.

---

## 2. MVP Scope

### In scope
1. Ingest IELTS-style reading passages (JSON) → chunk → embed → store in ChromaDB.
2. Retrieve passages by topic / difficulty / free-text query.
3. Generate IELTS-style questions from a retrieved passage via LLM (types: `true_false_notgiven`, `matching_heading`, `fill_blank`), with the correct answer stored alongside.
4. Score learner answers with rule-based matching.
5. Log attempts and error types per learner in SQLite.
6. Vocabulary: retrieve collocations/definitions from the knowledge base and quiz the learner.
7. Streamlit demo UI: choose topic → read passage → answer → see score + explanation.

### Out of scope
- Writing scoring, Speaking, Listening, audio, auth, payments, multi-tenant, cloud deploy, fine-tuning.
- Any LLM-based grading of Reading answers.

---

## 3. Tech Stack (fixed — discuss before substituting)

| Layer | Choice |
|---|---|
| Language | Python 3.11+ |
| Package mgmt | `uv` (fallback: `pip` + `requirements.txt`) |
| Vector DB | ChromaDB (persistent client, local dir `./data/chroma`) |
| Embeddings | `sentence-transformers` `all-MiniLM-L6-v2` (local) |
| LLM | Anthropic API via `anthropic` SDK; model name read from env `LLM_MODEL` |
| Backend | FastAPI + Pydantic v2 + Uvicorn |
| Relational DB | SQLite via SQLAlchemy 2.0 |
| Frontend | Streamlit |
| Tests | pytest (+ `httpx` TestClient for API) |
| Lint/format | ruff (lint + format), mypy (non-strict) |
| Config | `.env` + `pydantic-settings`; ship `.env.example`, never commit secrets |

---

## 4. Repository Structure

```
ielts-coach-ai/
├── README.md
├── pyproject.toml
├── .env.example
├── docs/                      # SPEC.md, LEARNING.md
├── data/
│   ├── raw/passages/          # JSON passages (schema §6)
│   ├── raw/vocab/             # JSON vocab entries
│   └── chroma/                # gitignored
├── src/ielts_coach/
│   ├── config.py
│   ├── schemas.py             # Pydantic models mirroring §6
│   ├── rag/
│   │   ├── chunking.py        # owner: leader
│   │   ├── embedding.py
│   │   ├── store.py           # Chroma wrapper
│   │   └── retriever.py       # owner: leader
│   ├── generation/
│   │   ├── prompts.py
│   │   └── question_gen.py
│   ├── scoring/
│   │   └── rules.py
│   ├── db/
│   │   ├── models.py
│   │   └── repository.py
│   ├── api/
│   │   ├── main.py
│   │   └── routes/{passages,questions,score,vocab,health,learners}.py
│   └── scripts/ingest.py      # CLI: load JSON → chunk → embed → store
├── ui/app.py                  # Streamlit
└── tests/
    ├── unit/
    ├── integration/
    └── fixtures/              # 3 sample passages
```

---

## 5. RAG Core Interfaces (owner: leader)

| File | Function(s) | What the tests verify |
|---|---|---|
| `rag/chunking.py` | `chunk_passage(text: str, passage_id: str, min_words: int = 50, max_words: int = 250, overlap_words: int = 20) -> list[Chunk]` | never splits mid-sentence; short paragraphs merged; long ones split with overlap; every chunk has `passage_id`, `chunk_index`, `text`, `word_count`; concatenation (minus overlaps) covers the full text |
| `rag/retriever.py` | `retrieve(query: str, k: int = 3, filters: dict \| None = None, min_score: float \| None = None, *, store: ChunkStore) -> list[RetrievedChunk]` | returns ≤ k results sorted by score desc; respects topic/difficulty filters; drops results below `min_score`; empty query raises `ValueError`; no-match returns `[]` not error |

Concept notes and reading links: `docs/LEARNING.md`.

Code that depends on these functions is written against the interface above. Integration tests that need the real implementation are marked `@pytest.mark.needs_rag_core` and are excluded from CI until both functions land.

---

## 6. Data Contracts

### Passage (`data/raw/passages/*.json`)
```json
{
  "passage_id": "p_001",
  "title": "string",
  "topic": "environment | technology | health | education | society | science | history",
  "difficulty": "band_5_6 | band_6_7 | band_7_8",
  "source": "string (required: origin / license note)",
  "text": "string (paragraphs separated by \\n\\n)",
  "questions": [
    {
      "question_id": "p_001_q01",
      "type": "true_false_notgiven | matching_heading | fill_blank",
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

### Vocab entry (`data/raw/vocab/*.json`)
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

Every file is validated with Pydantic at ingest time; invalid files are reported clearly and skipped.

### SQLite tables
- `learners(id, name, target_band, created_at)`
- `passages(...)` — passage metadata + text, so `/score` and `/questions/generate` don't depend on raw JSON at runtime
- `attempts(id, learner_id, question_id, module, user_answer, is_correct, created_at)`
- `error_log(id, learner_id, question_id, error_type, skill_tag, created_at)`
- `generated_questions(...)` — LLM output cache keyed by `(passage_id, prompt_version)`

`error_type` values: `wrong_answer`, `not_given_confusion`, `spelling`, `word_limit_exceeded`.

---

## 7. API Contract

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | liveness + Chroma/SQLite connectivity |
| POST | `/learners` | create a learner profile |
| GET | `/passages?topic=&difficulty=` | list passages (metadata only) |
| POST | `/passages/search` | `{query, k, filters}` → retrieved chunks |
| POST | `/questions/generate` | `{passage_id, n, types}` → LLM-generated questions (validated against schema, with correct answers) |
| POST | `/score` | `{learner_id, question_id, user_answer, module}` → `{is_correct, correct_answer, explanation, error_type}` and write to DB. Looks up the question in fixtures first, then in `generated_questions` |
| GET | `/learners/{id}/progress` | accuracy by skill_tag and question type |
| POST | `/vocab/quiz` | `{topic, band_level, n}` → multiple-choice vocab items; answers are scored via `/score` with `module="vocab"` |

All request/response bodies are Pydantic models. Errors return `{detail, code}` with the correct HTTP status.

---

## 8. Rule-based Scoring (`scoring/rules.py`)

- Normalize: lowercase, trim, collapse whitespace, strip all trailing `. , ; : ! ?` (then trim again). Apply it to **both** the learner's answer and the stored key.
- `true_false_notgiven`: accept `true/t`, `false/f`, `not given/ng`. Any mismatch where either the answer or the key is Not Given → `error_type = not_given_confusion`. Empty or unrecognised answers are always `wrong_answer`, even when the key is Not Given.
- `fill_blank`: match `correct_answer` or any `accepted_variants`; enforce the word limit stated in the question ("NO MORE THAN TWO WORDS") → `word_limit_exceeded`; Levenshtein distance ≤ 1 on a single word → incorrect with `error_type = spelling` (IELTS penalizes spelling).
- `matching_heading`: exact match on option label (roman numerals, case-insensitive).
- 100% unit-test coverage on this module, table-driven tests.

---

## 9. LLM Question Generation

- Prompt templates live in `generation/prompts.py`, versioned (`QUESTION_GEN_V1`).
- Ask the model for **JSON only**; strip code fences; validate with Pydantic; on failure retry once with the validation error appended; on second failure return HTTP 502 with details.
- Every generated question includes `correct_answer`, `explanation`, and the **evidence sentence** quoted from the passage. Reject any question whose evidence sentence is not found verbatim in the passage (anti-hallucination check). For Not Given answers, evidence must be `null`.
- Cache generated questions in SQLite keyed by `(passage_id, prompt_version)` to avoid repeat API cost.
- Mock the LLM in all tests (no network in CI).

---

## 10. Team Rules

1. **Plan first.** Open an issue with a short plan (files, tests, risks) before each phase. Contract changes (§5–§7) need leader approval.
2. **Small PRs.** One logical change per commit, PRs under ~300 lines. Conventional commits (`feat:`, `fix:`, `test:`, `docs:`, `chore:`).
3. **Tests with every change.** `ruff check`, `ruff format --check`, `mypy src`, and `pytest -m "not needs_rag_core"` pass before requesting review.
4. **No silent scope creep.** Anything outside §2 goes to an issue labelled `suggestion`; don't build it in the same PR.
5. **No secrets** in code, logs, or commits. Read keys from env only.
6. **Readable code.** Docstrings on every public function; comments explain *why*, not *what*. Prefer a clear loop over a clever one-liner.
7. **Data licensing.** Never scrape or reproduce copyrighted IELTS books. Passages must be original, self-written; the `source` field is mandatory.
8. **Be honest.** If a test is skipped, flaky, or a requirement isn't met, say so in the PR description.

---

## 11. Phases & Acceptance Criteria

Each phase ends with a short report in its milestone: what was built, how to verify, test results, open issues.

**Phase 0 — Bootstrap** ✅
- Repo structure, `pyproject.toml`, ruff/mypy/pytest config, `.env.example`, `README.md`, `/health` endpoint.
- ✅ `uv run pytest` passes; `uv run uvicorn ielts_coach.api.main:app` starts.

**Phase 1 — Schemas & Data** ✅
- Pydantic models for §6, 3 original fixture passages + 10 vocab entries, ingest validation report.
- ✅ Invalid JSON produces a readable error listing file + field.

**Phase 2 — RAG layer** (in progress)
- `embedding.py`, `store.py`, `scripts/ingest.py` done; `chunking.py` + `retriever.py` per §5.
- ✅ Ingest runs end-to-end; all `needs_rag_core` tests pass.

**Phase 3 — Scoring & DB**
- `scoring/rules.py` per §8, SQLAlchemy models, repository, `/score`, `/learners`, `/learners/{id}/progress`.
- ✅ 100% coverage on `scoring/rules.py`.

**Phase 4 — Question generation**
- `/questions/generate` per §9 with evidence check, caching, retries; mocked tests.
- ✅ A deliberately hallucinated mock response is rejected by the evidence check.

**Phase 5 — Vocab**
- Vocab ingest into its own Chroma collection, `/vocab/quiz`.

**Phase 6 — Streamlit UI**
- Pages: pick topic → read passage → answer → result with explanation → progress chart.
- UI calls the API only (no direct DB/Chroma access). Friendly error messages.
- ✅ Full demo flow works locally in < 5 commands documented in README.

**Phase 7 — Hardening**
- Retrieval eval script: 20 hand-written query→expected passage pairs, report hit@3 and MRR.
- Structured logging, response-time logging per endpoint, final README with architecture diagram (Mermaid).

---

## 12. Definition of Done (MVP)

- A learner can: create a profile → choose a topic → get a relevant passage → answer generated questions → receive correct rule-based scores with explanations → see progress by skill.
- All non-`needs_rag_core` tests green; lint + type checks clean.
- Retrieval eval reported with real numbers (no fabricated metrics).
- README lets a new teammate run the project from zero in under 15 minutes.
