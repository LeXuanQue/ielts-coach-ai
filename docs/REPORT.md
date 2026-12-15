# IELTS Coach AI: group report (skeleton)

> **IT159 Artificial Intelligence, group assessment, report and presentation, 30% of the module.**
> Zip the report and slides and submit on Blackboard **before 23:00, Fri 18 Dec 2026** (no 48-hour late window).
> 15-minute presentation: **Mon 21 Dec 2026, Lab A1.604.** Marks and feedback: 28 Dec. Pass mark: 50%.
>
> | Part | Section | Marks | Word budget (of 2500, in proportion to marks) |
> |---|---|---|---|
> | P1 | Introduction | 10 | 250 |
> | P2 | Related work | 20 | 500 |
> | P3 | Methodology | 30 | 750 |
> | P4 | Implementation and results | 30 | 750 |
> | P5 | Evaluation and conclusion | 10 | 250 |
>
> The brief does not say whether tables, references and appendices count towards 2500 words: **ask the lecturer.**
> A demo program is assessed together with the report.
>
> **Academic integrity:** at submission you confirm the work is your own, and text matching is used.
> The notes in this skeleton are prompts, not report text: write the prose yourselves. Check the module's rule on
> AI tools (parts of the repository were drafted with an AI assistant) and declare that use if the rule asks for it.
>
> Markers: `TODO(write)` prose to write; `TODO(measure)` a number from a real run, never an estimate;
> `TODO(owner)` a fact only B or C can supply; `TODO(verify)` a claim or reference to check at its source.
> Delete all notes before submission.

## 1. Introduction (P1, about 250 words)

The marking scheme asks for **scope, objectives and solution**. Section 4 is marked on whether its results follow what is promised here, so promise only what is built.

- **Overview:** a practice app for IELTS with five functions: Reading, Listening, Writing, Speaking and Vocabulary, plus progress tracking.
- **Problem statement:** `TODO(write)`: what a learner lacks when practising alone, and why this is a complex problem (open-ended answers have no answer key; speech has to be turned into text first; generated questions can be wrong).
- **Why it is needed:** `TODO(write)`: the case the presentation must also make.
- **Scope:** Writing Task 2 and Speaking Parts 1-2. Out of scope: Writing Task 1, Speaking Part 3, pronunciation scoring, accounts.
- **Objectives** (section 5 answers them one by one):
  1. Five working functions behind one interface.
  2. Deterministic scoring wherever an answer key exists.
  3. Rubric-based feedback for Writing and Speaking, always labelled an estimate.
  4. Find passages by meaning, measured with hit@3 and MRR.
- **Solution in one paragraph:** `TODO(write)`.

Do not promise a self-crawled corpus unless a real crawl has been run and its items are in the app.

## 2. Related work (P2, about 500 words)

The marking scheme: at least two applications reviewed (50-59), existing applications **and** tools and techniques (60-69), with **analysis and evaluation** of them (70-79).

### 2.1 Existing applications

Pick at least two or three, try each one, and record what you saw. `TODO(verify)` candidates: Cambridge "Write & Improve", ELSA Speak, a British Council or IDP IELTS practice app, a general chatbot used as a tutor.

| Application | Skills covered | How feedback is produced | Strength | Gap | Date tried |
|---|---|---|---|---|---|
| `TODO(write)` | | | | | |

### 2.2 Tools and techniques

For each: what it is, why it was chosen, one alternative and its trade-off.

| Technique | Starting reference (`TODO(verify)`: read it before citing) |
|---|---|
| Retrieval-augmented generation | Lewis et al., 2020, arXiv:2005.11401 |
| Sentence embeddings | Reimers and Gurevych, 2019 (Sentence-BERT), arXiv:1908.10084 |
| MiniLM | Wang et al., 2020, arXiv:2002.10957 |
| Speech recognition | Radford et al., 2022 (Whisper), arXiv:2212.04356 |
| LLM as a grader, and automated essay scoring | `TODO(write)`: find one survey or study and state its limits |

Be precise about "RAG". Checked in the code on 15 Dec: retrieved chunks are shown to the learner as search results and are **never sent to an LLM**. Question generation sends the full text of the one passage the learner has open, looked up by id; Writing and Speaking send only the prompt and the learner's own text. So the app does semantic retrieval plus separate LLM calls, not retrieval-augmented generation in the sense of Lewis et al. Say this openly, because a marker can ask.

### 2.3 Gap and position

`TODO(write)`: what the reviewed work leaves open and which part of it this project addresses. Claim no more than that.

## 3. Methodology (P3, about 750 words)

The marking scheme: full information, with **diagrams and solution described clearly** (70-79).

### 3.1 Architecture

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
    LLM[[LLM: Anthropic API or OpenAI-compatible endpoint]]
    ASR[faster-whisper]

    P --> R
    P --> W
    R --> RT
    R --> DB
    W --> LLM
    W --> ASR
    W --> DB
    R -->|question generation on request, then cached| LLM
```

### 3.2 Principles

1. Reading, Listening and Vocabulary have a ground truth: they are scored by rules, never by an LLM.
2. Writing and Speaking have none: an LLM grades against a fixed rubric, the result is labelled an estimate, and code does all arithmetic.
3. An LLM band is never presented as an official IELTS score.

### 3.3 Data

- Sources and licences: the allow-list in `docs/DATA_SOURCES.md`; NonCommercial sources and official IELTS material are excluded.
- `TODO(owner)`: who or what wrote the corpus (by hand, or drafted with an LLM). State it exactly. What the files say: nothing was crawled; all 8 passages, 3 listening scripts and 45 prompts are marked `license: "original"`; the README says vocabulary entries `v_040` to `v_050` were drafted with an LLM and still need a teammate's review; the listening audio was synthesised with the Windows speech synthesizer.
- Items are validated against a schema before ingestion. Passages, listening items and prompts carry `source` and `license`; vocabulary entries have neither field.

### 3.4 Retrieval

- Chunking: whole sentences only; short paragraphs merged; long ones split with an overlap of whole sentences. Defaults: 50 to 250 words, overlap up to 20.
- The query is embedded with the same model as the chunks; Chroma ranks by cosine distance; `score = 1 - distance`; topic and difficulty filters narrow the search first.

### 3.5 Question generation and rule-based scoring

- Questions are generated when the learner asks for them and are then cached, so the same passage does not cost a second call.
- Generated questions must pass an evidence check: the quoted evidence appears verbatim in the passage (NOT GIVEN answers carry no evidence). If any question fails, the whole reply is rejected and the model is asked once more with the error; a second failure returns an error.
- Answers are compared with a stored key, or a listed accepted variant, after normalising case, spaces and trailing punctuation. A wrong answer can also be labelled: NOT GIVEN confusion, spelling (one edit away, still marked wrong) or word limit exceeded.

### 3.6 Writing and Speaking feedback

```mermaid
sequenceDiagram
    participant U as Learner
    participant A as API
    participant S as faster-whisper
    participant L as LLM
    U->>A: essay, or audio recording
    opt Speaking
        A->>S: transcribe with word timestamps
        S-->>A: transcript
        A->>A: compute fluency metrics
    end
    A->>L: rubric prompt, learner text as delimited data
    L-->>A: JSON with criterion bands and quotes
    A->>A: validate, check quotes, compute overall band
    A-->>U: feedback labelled as an estimate
```

- Writing: four criteria. Speaking: three; pronunciation is not scored.
- Fluency metrics are computed in code from the word timestamps: words per minute, pauses of 0.5 s or more, longest pause, filler words and type-token ratio.
- Invalid JSON or a quote that is not in the learner text is retried once, then returns an error.
- Overall band: `floor(mean * 2 + 0.5) / 2`.

## 4. Implementation and results (P4, about 750 words)

The marking scheme: functions follow the introduction (60-69), **all five functions implemented** (70-79), a perfected demonstration (80 and above).

Repository: https://github.com/LeXuanQue/ielts-coach-ai (**currently private: the marker needs access before submission**).

### 4.1 Stack

Python, FastAPI, Pydantic v2, SQLite, ChromaDB, `all-MiniLM-L6-v2`, an LLM chosen with `LLM_PROVIDER` (Anthropic SDK, or any OpenAI-compatible endpoint such as Gemini, Groq, DeepSeek or Ollama), `faster-whisper`, Streamlit; pytest, ruff and mypy in CI with the LLM mocked.

Demo model, chosen by the leader on 15 Dec 2026: `qwen2.5:7b` on a local Ollama server (`LLM_PROVIDER=openai`), with `ASR_MODEL=base.en`. The grading prompts were written for Claude, so measure this model (section 4.4) before quoting any result. Known on 15 Dec, all on the leader's machine:

- `qwen2.5:1.5b` is not reliable for Writing: on one 255-word essay it failed every attempt, first on the 60 s request timeout, then, with a longer timeout, because it quoted text that is not in the essay. It did grade three other submissions (10 and 14 Dec, stored in the local database).
- `qwen2.5:7b` graded the same essay, taking 151 s in the one timed run. It needs `LLM_TIMEOUT_SECONDS` above 60, which exists only on the branch `fix/llm-timeout`, not yet on `main`.

### 4.2 The five functions

Fill a row only after running the flow in the demo setup, with a real LLM where the flow uses one. One screenshot each.

| Function | What the learner does | Verified on (date) | Figure |
|---|---|---|---|
| Reading | pick a topic, read, answer, get a rule-scored result | 15 Dec 2026 | [passage](screenshots/2026-12-15/01_reading.png), [score](screenshots/2026-12-15/01b_reading_score.png) |
| Vocabulary | take a quiz, get a scored result | 15 Dec 2026 | [quiz and score](screenshots/2026-12-15/03_vocabulary.png) |
| Listening | play audio, answer, see the transcript after answering | 15 Dec 2026 | [questions](screenshots/2026-12-15/02_listening.png), [transcript](screenshots/2026-12-15/02b_listening_transcript.png) |
| Writing | choose a Task 2 prompt, write, get feedback | 15 Dec 2026, `qwen2.5:7b` | [essay](screenshots/2026-12-15/04_writing.png), [feedback](screenshots/2026-12-15/04c_writing_strengths.png) |
| Speaking | record an answer, get transcript, metrics and feedback | 15 Dec 2026, `qwen2.5:1.5b`, **uploaded synthetic voice**; `TODO(measure)` with a real recording | [recorder](screenshots/2026-12-15/05_speaking.png), [feedback](screenshots/2026-12-15/05c_speaking_rubric.png) |

How the screenshots were made, so that no caption claims more: a script filled in the answers, an AI assistant wrote the essay and the spoken answer, and the Windows speech synthesizer read the answer aloud. The bands shown are therefore examples of the output, not results. Writing and Speaking used different models; repeat both with the final demo model.

### 4.3 Content in the app

Counted with `validate_data` on 15 Dec 2026, after the code freeze (unchanged since 8 Dec).

| Module | Team target | In the app |
|---|---|---|
| Reading passages | 40 | 8 |
| Listening items | 4 | 3 |
| Writing prompts | 10 | 15 |
| Speaking prompts | 15 | 30 |
| Vocabulary entries | 50 | 50 |

### 4.4 Experimental results

Report only measured numbers, each with its sample size.

**Retrieval.** hit@3: share of queries whose passage is among the first 3 chunks. MRR: mean of 1/rank of the first chunk of the right passage within the first 10. Run: `uv run python -m ielts_coach.scripts.eval_retrieval --compare` (adds the BM25 keyword baseline).

| Method | Queries | Passages | hit@3 | Chance hit@3 | MRR |
|---|---|---|---|---|---|
| MiniLM embeddings | `TODO(measure)` | `TODO(measure)` | `TODO(measure)` | `TODO(measure)` | `TODO(measure)` |
| BM25 | `TODO(measure)` | `TODO(measure)` | `TODO(measure)` | `TODO(measure)` | `TODO(measure)` |

State who wrote the queries. The first set was drafted by an AI assistant: a teammate who has not read the passages should rewrite it before any number is quoted. With few passages on different topics hit@3 saturates, so discuss MRR and the misranked queries. On the draft set (re-run on 15 Dec) embeddings and BM25 tie, so do not claim that embeddings are better unless the rewritten set shows it.

**Rule-based scoring.** 87 automated tests of the scoring rules and the scoring and vocabulary endpoints pass (15 Dec 2026). Run: `uv run pytest tests/unit/test_scoring_rules.py tests/integration/test_scoring_api.py tests/integration/test_vocab_api.py`.

**Writing grader.** `TODO(measure)`: with at least 10 human-banded essays, mean absolute error, signed error and share within 0.5 band. Without them, say so and report no accuracy. Run: `uv run python -m ielts_coach.scripts.eval_writing`.

**Speaking grader.** `TODO(measure)`: the same measures on human-banded transcripts, or say that none were available. Run: `uv run python -m ielts_coach.scripts.eval_speaking --details`.

**Grader stability.** `TODO(measure)`: spread of the overall band over repeated grading. Run: `uv run python -m ielts_coach.scripts.eval_stability --all --runs 5`.

**Speech recognition.** `TODO(measure)`: word error rate on a few recordings with known transcripts. Run: `uv run python -m ielts_coach.scripts.eval_asr`.

## 5. Evaluation and conclusion (P5, about 250 words)

The marking scheme: the evaluation **matches the analysis of the system** exactly and the conclusion is clear.

| Objective (section 1) | Evidence (section 4) | Met? |
|---|---|---|
| 1. Five working functions | 4.2 | `TODO(write)` |
| 2. Rule-based scoring | 4.2, 4.4 (87 tests) | `TODO(write)` |
| 3. Rubric feedback labelled as an estimate | 4.2, 4.4 | `TODO(write)` |
| 4. Retrieval by meaning, measured | 4.4 | `TODO(write)` |

- **Limits:** bands are estimates that were not validated against examiners; no pronunciation score; ASR errors carry into the feedback; small corpus; no rate limiting or accounts; the licence of the Listening voice is not yet verified.
- **Team and schedule:** `TODO(write)`: who did what, and what was cut because the first week slipped.
- **Conclusion and future work:** `TODO(write)`.

## References

`TODO(write)`: every cited paper, application and tool, with URL and access date.
