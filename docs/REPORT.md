# IELTS Coach AI: project report (skeleton)

> **Status: skeleton, started 6 Dec 2026. Draft due Wed 9 Dec (A), submission Mon 14 Dec.**
>
> How to use this file: every section says what goes in it and lists facts that are already settled in the repo.
> `TODO(measure)` marks a number that must come from a real run: never fill it with an estimate.
> `TODO(write)` marks prose still to be written. `TODO(owner)` marks a fact only B or C can supply.
> Delete these notes before submission.

## Abstract

`TODO(write)`: 150 words. What the system is (practice app for IELTS Reading, Listening, Writing, Speaking and Vocabulary), how it works (retrieval over a self-crawled corpus, rule-based scoring where an answer key exists, rubric-based LLM feedback where none does), what was measured, and the main limit (Writing and Speaking bands are estimates).

## 1. Introduction

- **Problem:** `TODO(write)`: why practising IELTS needs feedback and fresh material, and why a general chatbot is not enough (no answer key, no licence trail, no tracking across modules).
- **Goals (SPEC §1-2):** four skills plus Vocabulary, each as the thinnest working vertical slice; progress across modules; a corpus built by our own crawler from allow-listed sources.
- **Principles (SPEC §1):**
  1. Anything with a ground-truth answer (Reading, Listening, Vocab) is scored by deterministic rules, never by an LLM.
  2. Writing and Speaking have no ground truth: they are graded by an LLM against a fixed rubric and always labelled an **estimate**. Arithmetic (word counts, band averaging, rounding, timing metrics) is done in code.
  3. An LLM band is never presented as an official IELTS score.
- **Contributions and team:** see section 8.

## 2. System architecture

```mermaid
flowchart LR
    subgraph UI[Streamlit UI]
        P[Reading, Vocab, Listening, Writing, Speaking, Progress pages]
    end
    subgraph API[FastAPI backend]
        R[passages / questions / score / vocab / listening / learners]
        W[writing / speaking]
    end
    subgraph RAG[RAG core]
        CH[chunk_passage] --> EM[MiniLM embeddings] --> VS[(ChromaDB)]
        RT[retrieve] --> VS
    end
    DB[(SQLite: attempts, submissions)]
    LLM[[Anthropic API]]
    ASR[faster-whisper]

    P --> R
    P --> W
    R --> RT
    R --> DB
    R -->|rule-based scoring| R
    W --> LLM
    W --> ASR
    W --> DB
    R -.->|offline question generation| LLM
```

`TODO(write)`: one paragraph per box. Facts already settled (SPEC §3):

| Layer | Choice |
|---|---|
| Vector DB | ChromaDB, persistent local directory |
| Embeddings | `sentence-transformers/all-MiniLM-L6-v2`, run locally; cosine similarity |
| LLM | Anthropic API via the `anthropic` SDK; model name from `LLM_MODEL` |
| ASR | `faster-whisper`, CPU, int8; model name from `ASR_MODEL` |
| Backend | FastAPI, Pydantic v2, SQLite through SQLAlchemy 2.0 |
| Frontend | Streamlit |
| Quality gates | pytest, ruff, mypy; the LLM is always mocked in CI |

`TODO(owner)`: confirm the final `LLM_MODEL` and `ASR_MODEL` values actually used for the demo (the model ID in `.env.example` was not yet confirmed against a real call).

## 3. Data

### 3.1 Sources and licences

Built from the allow-list in `docs/DATA_SOURCES.md` (SPEC §13.1): Wikipedia (CC BY-SA 4.0), Wikinews, VOA Learning English (VOA-produced items only), and team-written or team-recorded material. Excluded on purpose: OpenStax and TED (NonCommercial), and any IELTS, Cambridge, British Council or IDP material. Leader decision of 25 Nov 2026: NonCommercial sources stay excluded, also for the coursework demo.

`TODO(owner)`: source table for the report (source, licence, items used, date terms were read). B owns this (final week).

### 3.2 Pipeline

```mermaid
flowchart LR
    F[fetch] --> C[clean] --> D[deduplicate] --> L[licence check] --> LB[label topic and difficulty]
    LB --> Q[generate questions + evidence check] --> S[data/staging]
    S -->|human review in a PR| RAW[data/raw] --> V[validate_data] --> I[ingest into Chroma]
```

- Politeness (SPEC §13.2): robots.txt respected, at most one request per second per host, descriptive User-Agent, raw cache.
- Nothing enters `data/raw/` without a human reviewing it in a PR.
- `TODO(owner)`: state honestly whether the crawler was built and how many items it produced. If the corpus was written by hand, say so here.

### 3.3 Corpus size against the targets

Targets were lowered on 25 Nov 2026 because Week 1 slipped (SPEC §12).

| Module | Target | Reached | Source of the number |
|---|---|---|---|
| Reading passages | 40 (20 reviewed by hand) | `TODO(measure)` | count in `data/raw/passages`; review count from B |
| Listening items | 4 | `TODO(measure)` | `data/raw/listening` |
| Writing prompts | 10 | `TODO(measure)` | `data/raw/writing` |
| Speaking prompts (Parts 1-2) | 15 | `TODO(measure)` | `data/raw/speaking` |
| Vocab entries | 50 | `TODO(measure)` | `data/raw/vocab` |

Say plainly where the targets were missed and why.

### 3.4 Difficulty labels

Difficulty combines readability features with an LLM judgement and its accuracy is **unverified** (SPEC §13.3). `TODO(measure)`: agreement on about 20 hand-checked items, if done; otherwise state that it was not checked.

## 4. Methods

### 4.1 Retrieval (RAG core)

- **Chunking:** whole sentences only; paragraphs shorter than the minimum are merged; no chunk above the maximum; pieces of a split paragraph overlap by whole sentences. Defaults: min 50 words, max 250, overlap up to 20. Why: an embedding squeezes a text into one vector, so a whole passage blurs its topics while single sentences lose context.
- **Retrieval:** the query is embedded with the same model as the chunks; Chroma returns the nearest chunks by cosine distance; `score = 1 - distance`; optional metadata filters (`topic`, `difficulty`) narrow the search before ranking.
- `TODO(write)`: one diagram or worked example of a query going through the pipeline.

### 4.2 Question generation and scoring (Reading, Listening, Vocab)

- Questions are generated offline by an LLM and must pass an **evidence check**: the quoted evidence has to appear verbatim in the text, otherwise the question is rejected.
- Scoring is rule-based: exact or normalised match against a stored answer. The LLM never grades these modules.

### 4.3 Writing and Speaking feedback

- Four Writing criteria (task response, coherence and cohesion, lexical resource, grammatical range and accuracy); three Speaking criteria (fluency and coherence, lexical resource, grammatical range and accuracy). Pronunciation is **not** scored.
- The prompt is a versioned constant and is stored with each result. Learner text goes in as delimited data, output must be valid JSON, quotes must appear verbatim in the learner text, and invalid output is retried once and then returns an error.
- Code computes word count, speaking metrics and the overall band: `floor(mean * 2 + 0.5) / 2` (half-up to the nearest 0.5, not Python's `round`).
- Speaking pipeline: upload, validate, `faster-whisper` with word timestamps, metrics (speech rate, pauses, fillers, type-token ratio), then the rubric prompt on transcript plus metrics.

## 5. Evaluation

Report only numbers that were measured (SPEC §14.5). Say how many items each number is based on.

### 5.1 Retrieval: hit@3 and MRR

- **Definitions:** hit@3 is the share of queries whose passage appears among the first 3 chunks; MRR is the mean of 1/rank of the first chunk of the right passage within the first 10 (0 if absent). Relevance is judged per passage, not per chunk. A chance baseline is reported next to the result: the expected hit@3 of picking 3 chunks at random.
- **Query set:** `data/eval/retrieval_queries.json`. SPEC asks for 20 hand-written queries; the working set has more, in four kinds (direct, paraphrase, detail, confusable). `TODO(write)`: say which set the reported numbers use.
- **Run:** `uv run python -m ielts_coach.scripts.eval_retrieval` (real MiniLM model, in-memory Chroma).

| Metric | Value |
|---|---|
| Queries | `TODO(measure)` |
| Passages in the index | `TODO(measure)` |
| hit@3 | `TODO(measure)` |
| MRR | `TODO(measure)` |
| Chance baseline for hit@3 | `TODO(measure)` |

**Must state in the report:**
- who wrote the queries. The first set was drafted by an AI assistant and not yet reviewed by a human; a teammate who has not read the passages should rewrite at least the paraphrase and detail queries before the numbers are quoted;
- with few passages on clearly different topics, hit@3 saturates, so MRR and the confusable queries are the informative part;
- any misranked query and why (read the "not ranked first" list of the run).

`TODO(optional)`: effect of chunk size and overlap, if time allows.

### 5.2 Writing sanity check

`TODO(measure)`: if at least 10 essays with a human-assigned band exist, report mean absolute error and the share within 0.5 band, with n. If no reference data exists, write that sentence explicitly and report no accuracy.

### 5.3 ASR

`TODO(measure)`: word error rate on a few recordings with known transcripts, with the sample size. State that Whisper-style models tend to drop fillers, so the filler count probably under-counts.

### 5.4 Grader stability

`TODO(measure)`: grade the same essay several times and report the spread of the overall band.

These checks are sanity checks, not a validation of the grader. Say that in the report.

## 6. Limits and risks

Write each as a plain statement, not an apology.

- Writing and Speaking bands are **estimates**, not IELTS scores; the grader has not been validated against examiners.
- Pronunciation is not scored; the Speaking score covers three of the four official criteria.
- ASR errors change the transcript, so grammar and vocabulary feedback inherits them.
- Corpus is small (see 3.3) and difficulty labels are unverified (3.4).
- The retrieval query set is small and partly AI-drafted (5.1).
- Writing Task 1 and Speaking Part 3 are not implemented.
- Speaking upload: the duration check runs after transcription, so a large upload still costs the full ASR time, and there is no rate limiting. Fine for a demo, not for production.
- Licences: the corpus mixes CC BY-SA, CC BY and public-domain sources; redistribution beyond the course demo needs the terms checked again (SPEC §13.1 is engineering guidance, not legal advice). The Listening demo audio was synthesised with a Windows voice whose licence was not yet verified (`docs/DATA_SOURCES.md`).
- No authentication or multi-user separation.
- Cost and latency of LLM calls: `TODO(measure)`.

## 7. Ethics and responsible use

`TODO(write)`: short. Estimated bands can mislead a learner; how the UI labels them; learner recordings are not stored beyond processing (confirm with C); only allow-listed, reusable material is used and no official IELTS material is reproduced.

## 8. Team and process

| Role | Owner | Area |
|---|---|---|
| A | LeXuanQue | RAG core, Reading/Vocab/Listening backend, progress, SPEC, review, report |
| B | TriRvn | crawler and data, Listening audio, prompts, Vocab, README |
| C | Ignacio | Writing and Speaking, schemas and DB, LLM rubric, ASR |

`TODO(write)`: process in 3 lines (one branch per issue, tests first, CI green, leader review within 24 hours). **Be honest about the schedule:** Week 1 slipped and the plan was re-dated on 25 Nov 2026; targets were lowered; which parts were delivered by whom is in the git history. `TODO(owner)`: each member checks their own paragraph.

## 9. Conclusion and future work

`TODO(write)`: what was achieved against the goals in section 1; what was cut (Writing Task 1, review recommendations, Speaking Part 3). Future work: more and reviewed data, a human-rated reference set for Writing and Speaking, pronunciation scoring, learner-adaptive practice from repeated mistakes.

## Appendix A. Reproduce the results

`TODO(owner)`: the README must let a new machine run the project from zero in under 15 minutes; copy the exact commands here after trying them on a clean machine.

```text
uv sync
uv run pytest
uv run python -m ielts_coach.scripts.ingest
uv run python -m ielts_coach.scripts.eval_retrieval
```

## Appendix B. References

`TODO(write)`: cite each source with a URL and access date: sentence-transformers (MiniLM), ChromaDB, faster-whisper, the Anthropic API documentation, the licence texts of every source used (`docs/DATA_SOURCES.md`).
