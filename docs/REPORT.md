# IELTS Coach AI: An Intelligent Practice System Combining Deterministic Scoring and Controlled Rubric Feedback

IT159 Artificial Intelligence — Group Project Report  
Team: LeXuanQue, TriRvn, Ignacio (`Ignaciol0`)  
Repository: <https://github.com/LeXuanQue/ielts-coach-ai> *(private repository; marker access required before submission)*

<!-- Pre-submission team checklist (excluded from word count; delete before submission):
1. Record the actual date each team member tested the 4 applications in Section 2.1.
2. Add a brief team contribution split in Section 5.2 if required by the lecturer.
3. Check docs/REPORT.md note on AI-tool declaration for IT159 coursework.
4. Re-export IELTS_Coach_AI_Report.docx after every change to this file.
-->

## 1. Introduction

Self-study IELTS candidates face an asymmetric feedback problem across exam skills. Reading and Listening provide unambiguous answer keys, allowing learners to check comprehension independently. Writing Task 2 and Speaking Parts 1–2 lack fixed keys, and speech must first be transcribed before linguistic feedback can be generated. Private tutoring solves this gap but is costly and unavailable for daily practice; general conversational chatbots give instant replies, yet enforce no rubric constraints and sometimes hallucinate mistakes.

IELTS Coach AI is needed to give solo learners immediate, structured, rubric-grounded practice across skills in one interface without misrepresenting automated bands as official scores. Scope covers five functions—Reading, Vocabulary, Listening, Writing Task 2, and Speaking Parts 1–2—plus a Progress page. Writing Task 1, Speaking Part 3, pronunciation scoring, user accounts, and rate limiting remain out of scope.

Four measurable objectives guide the design and Section 5 evaluation:
1. Deliver five working practice functions plus progress tracking behind one interface.
2. Score keyed tasks (Reading, Listening, Vocabulary) purely via deterministic rules.
3. Produce Writing and Speaking feedback using rubric-constrained LLM prompting with structural validation, code-computed rounding, and explicit estimate labels.
4. Enable semantic passage search via embeddings and evaluate retrieval using `hit@3` and Mean Reciprocal Rank (MRR) against a lexical baseline.

Our solution pairs a Streamlit interface with a FastAPI backend, SQLite persistence, ChromaDB search, local `faster-whisper` transcription, and a configurable LLM backend. Keyed routes never call an LLM; rubric routes validate schemas and verbatim learner quotes before rounding bands in code.

## 2. Related work

### 2.1 Existing applications

We reviewed four representative tools commonly used by IELTS candidates; Table 1 compares their capabilities and gaps.

*Table 1. Existing applications compared.*

| Application | Skills Covered | Feedback Mechanism | Key Strength | Primary Gap |
|---|---|---|---|---|
| Cambridge Write & Improve | Writing only | Proprietary automated grader | Instant holistic feedback & sentence highlights | No Reading, Listening, Vocabulary, or Speaking support |
| ELSA Speak | Speaking (pronunciation) | Acoustic phoneme-level ASR | Granular pronunciation & stress diagnostics | Limited evaluation of IELTS coherence, grammar range, or content |
| Official IELTS / British Council tests | Reading, Listening | Fixed answer keys | Authentic exam format and zero ambiguity | Static resources; no interactive feedback on Writing or Speaking |
| General chatbots (e.g., ChatGPT) | Ad-hoc across text skills | Unconstrained LLM prompting | Flexible explanations and conversational examples | No enforced rubric, risk of hallucinated quotes, no score tracking |

<!-- Verify first-hand trial dates for each application in Table 1 before final submission. -->

Commercial platforms solve narrow slices of preparation rather than an integrated workflow. Official mock tests offer strict repeatability for receptive skills, whereas dedicated AI apps specialise either in essays (Write & Improve) or acoustic pronunciation (ELSA Speak). Conversely, general chatbots handle essays flexibly but neither enforce IELTS-specific structural validation nor distinguish verified scores from heuristic estimates. Our design bridges this divide by combining deterministic exam marking for closed-key tasks with guardrailed rubric estimation for productive tasks.

### 2.2 Tools and techniques

**Automated Essay Scoring (AES) and LLM Rubric Grading.** Classical AES systems such as Project Essay Grade (Page, 1966) and e-rater (Attali & Burstein, 2006) train supervised statistical models on thousands of human-graded scripts. Because our student project has no large labelled essay corpus, we use prompt-based zero-shot grading against explicit IELTS descriptors. Mizumoto and Eguchi (2023) found that LLM essay scoring correlates meaningfully with human ratings as a formative aid, while warning against replacing human examiners; accordingly, every generated band is labelled an estimate and verified structurally in code.

**Dense Embeddings vs. Lexical Search.** Sentence-BERT (Reimers & Gurevych, 2019) encodes text spans into dense vectors so semantically similar meanings lie close under cosine similarity. We chose `all-MiniLM-L6-v2` (Wang et al., 2020) for compact local CPU inference (~90 MB). The natural alternative is BM25 (Robertson & Zaragoza, 2009), a probabilistic bag-of-words ranker requiring no neural weights. BM25 is faster and transparent for exact keyword matches, but struggles when learners search using paraphrases; Section 4.4 compares both directly.

**Retrieval-Augmented Generation (RAG).** RAG conditions generation on retrieved source documents to reduce unsupported claims (Lewis et al., 2020). In our application, retrieval only helps learners locate Reading passages by meaning: retrieved chunks are never sent to an LLM. The optional question generator instead receives the full passage the learner has open, looked up by id, and its output is rejected unless verbatim evidence exists in that text. The system therefore combines semantic retrieval with separate LLM calls rather than performing RAG in the sense of Lewis et al. Writing and Speaking grading likewise see only the learner's own delimited response. Unconstrained prompt-only question generation is the simpler alternative, but risks factual drift outside the source passage.

**Local Speech Recognition.** Whisper (Radford et al., 2022) achieves strong zero-shot English transcription with word timestamps. We selected `faster-whisper` (`base.en`, `int8` CPU execution) over cloud speech APIs (the alternative) to keep learner audio local and eliminate external audio-API fees. The trade-off is slower local CPU execution and sensitivity to noisy microphones, plus inability to judge phonological pronunciation from text alone.

### 2.3 Gap and position

Existing tools leave open a lightweight, transparent practice environment that unifies all four IELTS skills plus vocabulary under explicit epistemological boundaries: exact rule-based scoring wherever ground truth exists, and schema-verified rubric estimation where it does not. Notably, existing tools rarely expose quote-verification failures or separate algorithmic speech metrics (rate, pauses, fillers) from LLM commentary. IELTS Coach AI addresses that gap as an open, inspectable coursework prototype without claiming examiner-level calibration or outperforming specialised commercial engines.

## 3. Methodology

### 3.1 System architecture

![Figure 1. Two-tier system architecture separating deterministic receptive/retrieval pipelines from guardrailed LLM assessment.](img/architecture_paper.png)

Figure 1 illustrates our four-layer separation designed to isolate deterministic workflows from probabilistic AI calls:

- **Presentation layer (`Streamlit UI`, `127.0.0.1:8501`):** Six pages (`Reading`, `Vocabulary`, `Listening`, `Progress`, `Writing Task 2`, and `Speaking Part 1/2`) issue typed HTTP/JSON or multipart audio requests to the backend and render visual estimate badges where appropriate.
- **Application & validation layer (`FastAPI Backend`, `127.0.0.1:8000`):** Pydantic v2 contracts separate deterministic endpoints (`/passages`, `/vocab`, `/listening`, `/score`, `/learners`, plus cache-first `/questions/generate`) from AI-graded endpoints (`/writing/submit`, `/speaking/submit`). Separating routes guarantees Reading, Listening, and Vocabulary remain operational even without an LLM key.
- **Local storage & inference layer:** ChromaDB stores dense passage and vocabulary vectors (`all-MiniLM-L6-v2`), SQLite via SQLAlchemy stores learner profiles, question caches, and attempt histories, and `faster-whisper` transcribes recordings locally.
- **Configurable LLM layer (`LLM_PROVIDER`):** A unified factory supports Anthropic Claude (`anthropic`) and OpenAI-compatible `/chat/completions` endpoints (`openai`, via `httpx` with `temperature=0`, including local Ollama, Gemini, Groq, and DeepSeek).

### 3.2 Core principles

Three rules govern every backend computation: (1) Reading, Listening, and Vocabulary possess authoritative keys and are graded exclusively by deterministic string rules; (2) Writing and Speaking lack fixed keys, so an LLM supplies structured criterion assessments while Python computes all arithmetic; (3) every AI-derived band is tagged `is_estimate: true` and never presented as an official IELTS result.

### 3.3 Data pipeline and licensing

All content in `data/raw/` is governed by strict source and licence validation (`validate_data`) and the allow-list in `docs/DATA_SOURCES.md`, which explicitly excludes NonCommercial datasets (OpenStax CC BY-NC-SA 4.0, TED CC BY-NC-ND 4.0) and copyrighted commercial IELTS prep materials. Passages, listening items, and prompts carry mandatory `source` and `license` fields, currently all `license: "original"`; vocabulary entries have neither field. Passages, prompts, and core vocabulary were authored for this project (`v_040`–`v_050` drafted with an LLM and marked for teammate review). The three Listening WAV files (`l_001`–`l_003`) were synthesised from team-written scripts using Windows `System.Speech` (`Microsoft David Desktop`); because that TTS voice's redistribution licence remains unverified, they are restricted to coursework demonstration, and `make_listening_audio.ps1` documents reproducible local regeneration.

### 3.4 Semantic retrieval pipeline

Passages are segmented into chunks respecting whole sentence boundaries: short paragraphs are merged and long paragraphs split with up to 20 words of whole-sentence overlap, targeting 50–250 words per chunk. Both chunks and learner search queries are embedded with `all-MiniLM-L6-v2` and stored in ChromaDB (`passages` and `vocab` collections). Retrieval applies optional topic and difficulty metadata filters before ranking candidates by cosine similarity (`score = 1 - cosine_distance`), ensuring a query matches meaning rather than exact wording.

### 3.5 Question generation and deterministic scoring

On `/questions/generate`, the backend first checks the SQLite `generated_questions` cache; on a miss, it prompts the LLM for grounded comprehension items. Every generated question must cite a verbatim `evidence` substring found inside the passage (unless the answer is `NOT GIVEN`), otherwise the backend rejects it. Deterministic grading normalises whitespace, letter case, and trailing punctuation against `correct_answer` and `accepted_variants`. Exact spelling errors are marked incorrect—reflecting official IELTS Listening and Reading penalties—while surfacing explicit spelling feedback to the learner. Listening transcripts stay hidden in the UI until after submission.

### 3.6 Writing and Speaking rubric feedback

![Figure 2. Algorithmic grading pipeline with speech preprocessing, prompt sandboxing, single corrective retry, and fail-closed HTTP 502/503 isolation.](img/grading_pipeline_paper.png)

Figure 2 details the grading sequence shared by `/writing/submit` and `/speaking/submit`. For Speaking recordings (up to 60 s in Part 1, 135 s in Part 2), `faster-whisper` (`int8` CPU) transcribes speech with word-level timestamps, and `compute_metrics()` calculates duration, speech rate (words per minute), pauses `>= 0.5 s`, filler count (`um`, `uh`, `er`, `erm`, `hmm`), and type-token ratio (TTR) deterministically.

Learner text (essay or transcript) is wrapped inside explicit delimiters separately from the rubric system prompt. The LLM returns JSON containing criterion bands, diagnostic comments, and verbatim learner quotes. Our validator enforces two invariants: valid schema bounds and substring presence of every cited quote inside the submitted text. If validation fails, the backend retries once with the validation error; a second failure or upstream timeout returns a clean HTTP 502 envelope (503 when no LLM is configured) rather than inventing scores. Overall band is never delegated to the LLM—code computes `floor(mean * 2 + 0.5) / 2` across four criteria for Writing (Task Response, Coherence & Cohesion, Lexical Resource, Grammatical Range & Accuracy) and three criteria for Speaking (Fluency & Coherence, Lexical Resource, Grammatical Range & Accuracy), explicitly excluding Pronunciation because text transcripts preserve no acoustic phonology.

## 4. Implementation and results

### 4.1 Tech stack and verification tooling

The application runs on Python 3.11 using FastAPI, Pydantic v2, SQLite/SQLAlchemy, ChromaDB, `sentence-transformers` (`all-MiniLM-L6-v2`), `faster-whisper`, Streamlit, and the `anthropic` and `httpx` clients. A unified LLM factory switches seamlessly between Anthropic Claude and any OpenAI-compatible `/chat/completions` endpoint configured in `.env`, sending `temperature=0` only to the latter (current Claude models reject sampling parameters) and timing out cleanly on unresponsive hosts.

Continuous integration enforces `ruff check`, `ruff format --check`, `mypy src`, and `pytest` on every pull request. Before live demonstrations, a dedicated `preflight` command runs eight automated readiness checks: schema validation across `data/raw/`, Chroma `passages` and `vocab` index coverage, presence of Listening WAV files, configured LLM settings (redacting API keys and host paths), offline Hugging Face embedding cache availability, `faster-whisper` package plus cached `base.en` model weights, and API health status.

### 4.2 Implemented functions and live verification

All five modules plus Progress are implemented end to end in `ui/views/` (Table 2). In `tests/integration/test_demo_flow.py`, Streamlit `AppTest` verifies the complete learner path—profile creation, semantic search, deterministic scoring, post-submit Listening transcripts, Writing/Speaking estimate labels, Progress tracking, and clean UI error alerts on HTTP 502/503—against test doubles (`FakeRubricLLM`, `FakeASR`).

We also verified the live non-mocked pipeline on `main` (`34b7f79`) plus the configurable LLM timeout (PR 47), with `LLM_PROVIDER=openai`, local Ollama (`qwen2.5:7b`), and `faster-whisper base.en` (`int8` CPU). A scripted browser walkthrough (15 Dec 2026, Learner #16; Figures 4–9) recorded Reading `5/7`, Vocabulary `1/5`, Listening `4/5` with revealed transcript, Writing `7.0` (`255` words), Speaking `7.0` (`146.8` WPM on a 27 s WAV), and Progress (`17` answers, `59%` correct). These values show the output, not learner performance: a script chose the answers, an AI assistant wrote the essay and spoken answer, and the voice was synthetic. The smaller `qwen2.5:1.5b` failed on the same essay, first exceeding the former 60 s timeout, then citing quotes absent from the text.

*Table 2. Functions and live verification.*

| Module | Learner Workflow | Scoring Method | Verified (15 Dec 2026) | Figure |
|---|---|---|---|---|
| Reading | Semantic search, passage, submit answers | Deterministic rules | Score `5/7` (`p_001`) | Figure 4 |
| Vocabulary | Topic/band quiz, submit MCQs | Deterministic rules | Score `1/5` | Figure 5 |
| Listening | Play audio, submit, view transcript | Deterministic rules | Score `4/5` + transcript | Figure 6 |
| Writing Task 2 | Timed essay, submit for rubric review | LLM rubric (4 criteria) + code | Est. band `7.0` (`qwen2.5:7b`) | Figure 7 |
| Speaking Part 1/2 | Record or upload audio, metrics & band | `faster-whisper` + metrics + LLM (3) | Est. band `7.0` (`qwen2.5:7b`, `base.en`) | Figure 8 |
| Progress | Skill accuracy and estimated band trend | SQLite aggregation | `17` scored, `7.0` / `7.0` | Figure 9 |

![Figure 4. Reading page.](img/ui_reading.png)

![Figure 5. Vocabulary page.](img/ui_vocabulary.png)

![Figure 6. Listening page.](img/ui_listening.png)

![Figure 7. Writing page.](img/ui_writing.png)

![Figure 8. Speaking page.](img/ui_speaking.png)

![Figure 9. Progress page.](img/ui_progress.png)

### 4.3 Corpus and software test suite

Running `validate_data` on 13 December 2026 confirmed zero schema or evidence errors across all 106 content items (Table 3). Reading and Listening currently sit below original team targets because large-scale crawling from allow-listed sources was deferred in favour of curated, verifiable original items. Every question in `passages/` and `listening/` satisfied strict `question_id` naming and verbatim `evidence` substring rules.

*Table 3. Content in the app.*

| Content Type | Original Target | Verified in App | Notes |
|---|---|---|---|
| Reading passages | 40 | 8 | Original passages with hand-written questions & verbatim evidence |
| Listening items | 4 | 3 | Team scripts + Windows SAPI WAVs (`l_001`–`l_003`) |
| Writing prompts | 10 | 15 | Original Task 2 prompts |
| Speaking prompts | 15 | 30 | Original Part 1 & Part 2 cue cards |
| Vocabulary entries | 50 | 50 | `v_040`–`v_050` LLM-drafted, awaiting human review |

Running the full automated suite with all LLM keys unset (`uv run --no-sync pytest -q`, 13 December 2026) achieved **554 passed, 2 skipped** in `89.71 s`. The two skips are intentional environment guards: the slow live-model embedding test (`RUN_SLOW=1`) and Windows `System.Speech` synthesis under restricted permissions. Because CI replaces external models with deterministic fakes, automated tests establish software correctness, prompt invariants, and error isolation rather than human-equivalent grading validity.

### 4.4 Experimental results

**Retrieval evaluation (`eval_retrieval --compare`).** On 13 December 2026 (`HF_HUB_OFFLINE=1`), we evaluated `all-MiniLM-L6-v2` against BM25 over 32 queries spanning the 8 passages (chunks of 50–250 words, 20-word overlap, top 10 chunks inspected; Table 4). Selecting 3 chunks uniformly at random yields chance `hit@3 = 0.34`.

*Table 4. Retrieval results; query-type columns show hit@3 / MRR.*

| Method | Overall `hit@3` | Overall MRR | Direct (`n=8`) | Paraphrase (`n=8`) | Detail (`n=4`) | Confusable (`n=12`) |
|---|---|---|---|---|---|---|
| MiniLM (`all-MiniLM-L6-v2`) | 1.00 (32/32) | 0.98 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 0.96 |
| BM25 (lexical baseline) | 1.00 (32/32) | 0.98 | 1.00 / 1.00 | 1.00 / 0.94 | 1.00 / 1.00 | 1.00 / 1.00 |

![Figure 3. Retrieval Mean Reciprocal Rank (MRR@10) comparison between MiniLM embeddings and lexical BM25 across query categories.](img/retrieval_comparison_paper.png)

Both methods tied overall (`hit@3 = 1.00`, `MRR = 0.98`), revealing complementary strengths: MiniLM ranked paraphrase query `q10` (motorised pedal bikes for older commuters) first where BM25 missed rank 1 due to differing vocabulary, whereas BM25 ranked confusable query `q27` (feeling isolated and sleeping badly) first while MiniLM placed a sleep passage (`p_003`) ahead of the target social-prescribing passage (`p_005`). Two limitations qualify this result strictly: with only 8 topically distinct passages, `hit@3` saturates rapidly; and `data/eval/retrieval_queries.json` remains an unreviewed AI-written query set whose phrasing likely overstates real learner performance until rewritten by an annotator unfamiliar with the texts.

**Writing accuracy, grader stability, and speech WER.** Complete evaluation CLIs are implemented and tested against fake providers: `eval_writing` computes mean absolute error, signed bias, and share within 0.5 band; `eval_stability` measures multi-run band standard deviation; `eval_speaking` audits Speaking predictions; and `eval_asr` computes word error rate via word-level edit distance with contraction and number normalisation. Two were run on 15 December 2026. Grading one AI-written 255-word essay five times with `qwen2.5:7b` returned band `7.0` every time (standard deviation `0.00`), as expected at `temperature=0`; this shows repeatability, not accuracy. `faster-whisper base.en` reached `1.8%` WER (9 edits in 507 words) on our three Listening recordings, whose clear synthetic voice makes the figure optimistic for real learners. No grading accuracy is reported, because the repository does not yet hold `>= 10` human-banded essays or human-recorded audio with reference transcripts.

## 5. Evaluation and conclusion

### 5.1 Objectives evaluation

Table 5 maps each objective from Section 1 honestly against implemented features and verified measurements from Section 4.

*Table 5. Objectives against evidence.*

| Objective (Section 1) | Evidence (Section 4) | Status |
|---|---|---|
| 1. Five working functions + Progress in one UI | `test_demo_flow.py` + 15 Dec live walkthrough (4.2, Figures 4–9) | **Met** |
| 2. Deterministic rule-based scoring on keyed skills | Reading, Listening, Vocabulary handlers & unit tests (4.2, 4.3) | **Met** |
| 3. Rubric-aligned Writing/Speaking estimates with quote checks | Live run (15 Dec), `554` passing tests (13 Dec); no human-banded benchmark yet (4.2, 4.4) | **Partially met** (implemented, accuracy unmeasured) |
| 4. Semantic passage search measured via `hit@3` and MRR | `eval_retrieval --compare`: `hit@3 = 1.00`, `MRR = 0.98` over 32 queries (4.4) | **Partially met** (ties BM25 on AI-drafted queries) |

### 5.2 Limitations

Seven practical limitations remain: (1) Writing and Speaking bands are uncalibrated estimates that cannot replace certified IELTS examiners; (2) Speaking excludes phonological Pronunciation scoring; (3) `faster-whisper` transcription mistakes propagate directly into Speaking rubric feedback; (4) the small 8-passage corpus limits semantic search differentiation against lexical BM25; (5) local CPU inference with `qwen2.5:7b` took about 150 s per essay, making cloud or GPU-accelerated endpoints preferable during multi-user practice; (6) user accounts and API rate limiting are absent; and (7) the Windows SAPI speech synthesis licence for demo clips `l_001`–`l_003` remains unverified.

### 5.3 Conclusion and future work

IELTS Coach AI demonstrates that uniting strict deterministic marking with schema- and quote-verified LLM feedback yields a transparent, reliable IELTS practice prototype across all exam skills. By isolating keyed scoring from rubric estimation and gracefully handling upstream AI outages rather than fabricating grades, the architecture prioritises learner trust. Immediate next steps are collecting `>= 10` human-banded essays and recorded reference audio to measure empirical MAE and WER on real learners via existing evaluation scripts; rewriting retrieval queries by an independent annotator; reviewing vocabulary items `v_040`–`v_050`; and expanding Reading passages from allow-listed Creative Commons sources.

## References

- Attali, Y., & Burstein, J. (2006). Automated essay scoring with e-rater V.2. *Journal of Technology, Learning, and Assessment*, 4(3).
- British Council / IELTS Official Practice Materials. <https://ielts.org>
- Cambridge University Press & Assessment. *Write & Improve*. <https://writeandimprove.com>
- ELSA Corp. *ELSA Speak*. <https://elsaspeak.com>
- Lewis, P., Perez, E., Piktus, A., Petroni, F., Karpukhin, V., Goyal, N., et al. (2020). Retrieval-augmented generation for knowledge-intensive NLP tasks. *Advances in Neural Information Processing Systems (NeurIPS)*. arXiv:2005.11401.
- Mizumoto, A., & Eguchi, M. (2023). Exploring the potential of using an AI language model for automated essay scoring. *Research Methods in Applied Linguistics*, 2(2), 100050.
- Page, E. B. (1966). The imminence of grading essays by computer. *Phi Delta Kappan*, 47(5), 238–243.
- Radford, A., Kim, J. W., Xu, T., Brockman, G., McLeavey, C., & Sutskever, I. (2022). Robust speech recognition via large-scale weak supervision. arXiv:2212.04356.
- Reimers, N., & Gurevych, I. (2019). Sentence-BERT: Sentence embeddings using Siamese BERT-networks. *EMNLP-IJCNLP*. arXiv:1908.10084.
- Robertson, S., & Zaragoza, H. (2009). The probabilistic relevance framework: BM25 and beyond. *Foundations and Trends in Information Retrieval*, 3(4), 333–389.
- Wang, W., Wei, F., Dong, L., Bao, H., Yang, N., & Zhou, M. (2020). MiniLM: Deep self-attention distillation for task-agnostic compression of pre-trained transformers. *Advances in Neural Information Processing Systems (NeurIPS)*. arXiv:2002.10957.
