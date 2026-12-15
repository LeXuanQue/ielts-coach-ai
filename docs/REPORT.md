# IELTS Coach AI: An Intelligent Practice System Combining Deterministic Scoring and Controlled Rubric Feedback

![HCMIU logo](img/hcmiu_logo.png)

**University:** Viet Nam National University Ho Chi Minh City – International University  
**School:** School of Computer Science and Engineering  
**Document:** Group Project Report  
**Module:** IT159 Artificial Intelligence  
**Lecturer:** [[LECTURER NAME]]  
**Class / group:** [[CLASS OR GROUP NUMBER]]  
**Place and date:** Ho Chi Minh City, December 2026  
**Repository:** <https://github.com/LeXuanQue/ielts-coach-ai>

| No. | Full name | Student ID |
|---|---|---|
| 1 | Lê Xuân Quế | ITDSIU25036 |
| 2 | Trịnh Minh Trí | ITITIU24069 |
| 3 | Ignacio Leal Sánchez | IT26EX011 |

<!-- contents: the Word export puts the table of contents and the lists of figures and tables here -->

## List of abbreviations

| Abbreviation | Meaning |
|---|---|
| AES | Automated essay scoring |
| API | Application programming interface |
| ASR | Automatic speech recognition |
| BM25 | Best Matching 25, a keyword ranking function |
| CEFR | Common European Framework of Reference for Languages |
| IELTS | International English Language Testing System |
| LLM | Large language model |
| MRR | Mean reciprocal rank |
| RAG | Retrieval-augmented generation |
| TTR | Type-token ratio |
| WER | Word error rate |
| WPM | Words per minute |

## 1. Introduction

IELTS candidates who study alone get uneven feedback. Reading and Listening have answer keys, so learners can check themselves. Writing Task 2 and Speaking have no fixed key, and speech must be transcribed before its language can be assessed. Private tutoring fills this gap but is costly and not available every day. General chatbots reply instantly, yet apply no fixed rubric and can report mistakes that the learner never made.

IELTS Coach AI is needed to give these learners immediate, structured practice in one interface without presenting automated bands as official scores. It covers five functions (Reading, Vocabulary, Listening, Writing Task 2, and Speaking Parts 1–2) plus a Progress page. Writing Task 1, Speaking Part 3, pronunciation scoring, user accounts, and rate limiting are out of scope.

Four measurable objectives guide the design and the evaluation in Chapter 5:
1. Deliver five working practice functions plus progress tracking behind one interface.
2. Score keyed tasks (Reading, Listening, Vocabulary) purely via deterministic rules.
3. Produce Writing and Speaking feedback using rubric-constrained LLM prompting with structural validation, code-computed rounding, and explicit estimate labels.
4. Enable semantic passage search via embeddings and evaluate retrieval using `hit@3` and Mean Reciprocal Rank (MRR) against a lexical baseline.

Our solution pairs a Streamlit interface with a FastAPI backend, SQLite persistence, ChromaDB search, local `faster-whisper` transcription, and a configurable LLM backend. Keyed routes never call an LLM; rubric routes validate schemas and verbatim learner quotes before rounding bands in code.

## 2. Related work

### 2.1 Existing applications

Table 2.1 compares four tools that IELTS candidates can use. It is based on the providers' public pages and one published paper, read on 15 December 2026, not on a user trial; the chatbot row is our own assessment.

*Table 2.1 – Existing applications compared*

| Application | Skills Covered | Feedback Mechanism | Key Strength | Primary Gap |
|---|---|---|---|---|
| Cambridge Write & Improve [1] | Writing | Supervised machine learning trained on learner essays | Estimated CEFR level with word- and sentence-level feedback | Does not assess how well an essay answers the question |
| ELSA Speech Analyzer [2] | Speaking | Speech recognition with pronunciation, fluency, grammar, and vocabulary models | Its developers report a 0.897 correlation with human grades on 50 mock IELTS tests | Speaking only; proprietary cloud service |
| British Council IELTS Ready [3] | All four | Answer keys, model answers, and AI feedback | Official test format with estimated scores | Most practice tests unlock only after booking a test |
| General chatbots (e.g., ChatGPT) | Depends on the prompt | General-purpose LLM | Flexible explanations and conversation | No fixed rubric or check that quoted errors are real |

The comparison shows two things. First, specialised tools are strong in one skill: ELSA already reports fillers, speech rate, and pauses, and has been compared with human grades, which our Speaking module has not. Second, the broadest service, IELTS Ready, ties most of its practice tests to a paid booking. Chatbots are the most flexible option but leave the rubric and the checking to the learner. We therefore do not compete on grading accuracy. We focus on making clear how each score is produced.

### 2.2 Tools and techniques

**Automated essay scoring and LLM grading.** Classical systems such as Project Essay Grade [4] and e-rater [5] fit statistical models to essays graded by humans. We have no such corpus, so we prompt an LLM with explicit IELTS criteria instead. Mizumoto and Eguchi [6] scored 12,100 TOEFL essays with GPT-3 and found a certain level of accuracy and reliability, useful as support for human raters; adding linguistic features improved it. We therefore label every band an estimate and check its structure in code.

**Dense embeddings and lexical search.** Sentence-BERT [7] encodes text spans into dense vectors so semantically similar meanings lie close under cosine similarity. We chose `all-MiniLM-L6-v2` [8] for compact local CPU inference (~90 MB). The natural alternative is BM25 [9], a probabilistic bag-of-words ranker requiring no neural weights. BM25 is fast and transparent for exact keywords but can miss paraphrases; Section 4.4 compares both.

**Retrieval-augmented generation (RAG).** RAG conditions generation on retrieved source documents to reduce unsupported claims [10]. In our application, retrieval only helps learners locate Reading passages by meaning: retrieved chunks are never sent to an LLM. The optional question generator instead receives the full passage the learner has open, looked up by id, and its output is rejected unless verbatim evidence exists in that text. The system therefore combines semantic retrieval with separate LLM calls; it is not RAG in the sense of [10]. Full RAG would help with a corpus too large to pass whole, but our passages fit in one prompt.

**Speech recognition.** Whisper [11] transcribes English well without task-specific training. We run it locally through `faster-whisper` (`base.en`, `int8` on CPU) instead of a cloud speech API, so learner audio stays on the machine and costs nothing per request. The trade-offs are slower processing, sensitivity to noise, and no information about pronunciation.

### 2.3 Gap and position

The AI scoring in these services is closed: learners see a score but cannot inspect how it was computed. IELTS Coach AI addresses this with an open prototype that covers all four skills and vocabulary. Answers with a key are scored by rules anyone can read. Writing and Speaking bands come from an LLM, but the system rejects feedback that quotes text the learner did not write. We do not claim examiner-level accuracy or better results than these services.

## 3. Methodology

### 3.1 System architecture

![Figure 3.1 – System architecture: (a) rule-based scoring and retrieval, (b) LLM assessment](img/architecture_paper.png)

Figure 3.1 shows two pipelines, which keep rule-based scoring apart from AI grading. They share four layers:

- **Presentation layer (`Streamlit UI`, `127.0.0.1:8501`):** Six pages (`Reading`, `Vocabulary`, `Listening`, `Progress`, `Writing Task 2`, and `Speaking Part 1/2`) issue typed HTTP/JSON or multipart audio requests to the backend and render visual estimate badges where appropriate.
- **Application & validation layer (`FastAPI Backend`, `127.0.0.1:8000`):** Pydantic v2 contracts separate the rule-based endpoints (`/passages`, `/vocab`, `/listening`, `/score`, `/learners`) from those that call an LLM (`/questions/generate`, `/writing/submit`, `/speaking/submit`). Reading, Listening, and Vocabulary therefore work without an LLM.
- **Local storage & inference layer:** ChromaDB stores dense passage and vocabulary vectors (`all-MiniLM-L6-v2`), SQLite via SQLAlchemy stores learner profiles, question caches, and attempt histories, and `faster-whisper` transcribes recordings locally.
- **Configurable LLM layer (`LLM_PROVIDER`):** A unified factory supports Anthropic Claude (`anthropic`) and OpenAI-compatible `/chat/completions` endpoints (`openai`, via `httpx` with `temperature=0`, including local Ollama, Gemini, Groq, and DeepSeek).

### 3.2 Core principles

Three rules govern every backend computation: (1) Reading, Listening, and Vocabulary possess authoritative keys and are graded exclusively by deterministic string rules; (2) Writing and Speaking lack fixed keys, so an LLM supplies structured criterion assessments while Python computes all arithmetic; (3) every AI-derived band is tagged `is_estimate: true` and never presented as an official IELTS result.

### 3.3 Data pipeline and licensing

Content in `data/raw/` is checked against a schema (`validate_data`). External sources must be on the allow-list in `docs/DATA_SOURCES.md`, which excludes NonCommercial datasets (OpenStax CC BY-NC-SA 4.0, TED CC BY-NC-ND 4.0) and copyrighted commercial IELTS prep materials. Passages, listening items, and prompts carry mandatory `source` and `license` fields, currently all `license: "original"`; vocabulary entries have neither field. All content was written for this project (`v_040`–`v_050` drafted with an LLM and marked for teammate review). The three Listening WAV files (`l_001`–`l_003`) were synthesised from project scripts using Windows `System.Speech` (`Microsoft David Desktop`); because that TTS voice's redistribution licence remains unverified, they are used only for this coursework.

### 3.4 Semantic retrieval pipeline

Passages are segmented into chunks respecting whole sentence boundaries: short paragraphs are merged and long paragraphs split with up to 20 words of whole-sentence overlap, targeting 50–250 words per chunk. Both chunks and learner search queries are embedded with `all-MiniLM-L6-v2` and stored in ChromaDB (`passages` and `vocab` collections). Retrieval applies optional topic and difficulty metadata filters before ranking candidates by cosine similarity (`score = 1 - cosine_distance`), so a query can match meaning rather than exact wording.

### 3.5 Question generation and deterministic scoring

On `/questions/generate`, the backend first checks the SQLite `generated_questions` cache; on a miss, it prompts the LLM for grounded comprehension items. Every generated question must cite a verbatim `evidence` substring found inside the passage (unless the answer is `NOT GIVEN`), otherwise the backend rejects it. Deterministic grading normalises whitespace, letter case, and trailing punctuation against `correct_answer` and `accepted_variants`. Spelling errors are marked wrong, as in the real test, but labelled so that the learner sees why. For generated questions the stored key itself comes from the LLM, so it can be wrong. Listening transcripts stay hidden in the UI until after submission.

### 3.6 Writing and Speaking rubric feedback

![Figure 3.2 – Algorithmic grading pipeline with speech preprocessing, prompt sandboxing, single corrective retry, and fail-closed HTTP 502/503 isolation](img/grading_pipeline_paper.png)

Figure 3.2 details the grading sequence shared by `/writing/submit` and `/speaking/submit`. For Speaking recordings (up to 60 s in Part 1, 135 s in Part 2), `faster-whisper` (`int8` CPU) transcribes speech with word-level timestamps, and `compute_metrics()` calculates duration, speech rate (words per minute), pauses `>= 0.5 s`, filler count (`um`, `uh`, `er`, `erm`, `hmm`), and type-token ratio (TTR) deterministically.

Learner text (essay or transcript) is wrapped inside explicit delimiters separately from the rubric system prompt. The LLM returns JSON containing criterion bands, diagnostic comments, and verbatim learner quotes. Our validator enforces two invariants: valid schema bounds and substring presence of every cited quote inside the submitted text. If validation fails, the backend retries once with the validation error; a second failure or upstream timeout returns a clean HTTP 502 envelope (503 when no LLM is configured) rather than inventing scores. Overall band is never delegated to the LLM—code computes `floor(mean * 2 + 0.5) / 2` across four criteria for Writing (Task Response, Coherence & Cohesion, Lexical Resource, Grammatical Range & Accuracy) and three criteria for Speaking (Fluency & Coherence, Lexical Resource, Grammatical Range & Accuracy). Pronunciation is not scored, because a transcript does not preserve it.

## 4. Implementation and results

### 4.1 Tech stack and verification tooling

The application runs on Python 3.11 using FastAPI, Pydantic v2, SQLite/SQLAlchemy, ChromaDB, `sentence-transformers` (`all-MiniLM-L6-v2`), `faster-whisper`, Streamlit, and the `anthropic` and `httpx` clients. A unified LLM factory switches seamlessly between Anthropic Claude and any OpenAI-compatible `/chat/completions` endpoint configured in `.env`, sending `temperature=0` only to the latter (current Claude models reject sampling parameters) and timing out cleanly on unresponsive hosts.

Continuous integration enforces `ruff check`, `ruff format --check`, `mypy src`, and `pytest` on every pull request. Before live demonstrations, a dedicated `preflight` command runs eight automated readiness checks: schema validation across `data/raw/`, Chroma `passages` and `vocab` index coverage, presence of Listening WAV files, configured LLM settings (without printing the API key), offline Hugging Face embedding cache availability, `faster-whisper` package plus cached `base.en` model weights, and API health status.

### 4.2 Implemented functions and live verification

All five modules plus Progress are implemented end to end in `ui/views/` (Table 4.1). In `tests/integration/test_demo_flow.py`, Streamlit `AppTest` verifies the complete learner path—profile creation, semantic search, deterministic scoring, post-submit Listening transcripts, Writing/Speaking estimate labels, Progress tracking, and clean UI error alerts on HTTP 502/503—against test doubles (`FakeRubricLLM`, `FakeASR`).

We also ran the real pipeline with a local Ollama model (`qwen2.5:7b`) and `faster-whisper base.en`, both on CPU. A scripted browser walkthrough (15 Dec 2026, Learner #16; Figures 4.1–4.6) recorded Reading `5/7`, Vocabulary `1/5`, Listening `4/5` with revealed transcript, Writing `7.0` (`255` words), Speaking `7.0` (`146.8` WPM on a 27 s WAV), and Progress (`17` answers, `59%` correct). These values show the output, not learner performance: a script chose the answers, an AI assistant wrote the essay and spoken answer, and the voice was synthetic. The smaller `qwen2.5:1.5b` failed on the same essay: it was too slow for the original 60 s limit and then quoted text that was not in the essay, which the validator rejected.

*Table 4.1 – Functions and live verification*

| Module | Learner Workflow | Scoring Method | Verified (15 Dec 2026) | Figure |
|---|---|---|---|---|
| Reading | Open a passage, submit answers | Deterministic rules | Score `5/7` (`p_001`) | 4.1 |
| Vocabulary | Topic/band quiz, submit MCQs | Deterministic rules | Score `1/5` | 4.2 |
| Listening | Play audio, submit, view transcript | Deterministic rules | Score `4/5` + transcript | 4.3 |
| Writing Task 2 | Timed essay, submit for rubric review | LLM rubric (4 criteria) + code | Est. band `7.0` (`qwen2.5:7b`) | 4.4 |
| Speaking Part 1/2 | Record or upload audio, metrics & band | `faster-whisper` + metrics + LLM (3) | Est. band `7.0` (`qwen2.5:7b`, `base.en`) | 4.5 |
| Progress | Skill accuracy and estimated band trend | SQLite aggregation | `17` scored, `7.0` / `7.0` | 4.6 |

![Figure 4.1 – Reading page with a passage and its questions](img/ui_reading.png)

![Figure 4.2 – Vocabulary quiz with its score](img/ui_vocabulary.png)

![Figure 4.3 – Listening page with the recording and questions](img/ui_listening.png)

![Figure 4.4 – Writing feedback on four criteria](img/ui_writing.png)

![Figure 4.5 – Speaking transcript, fluency measures, and bands](img/ui_speaking.png)

![Figure 4.6 – Progress page](img/ui_progress.png)

### 4.3 Corpus and software test suite

Running `validate_data` on 15 December 2026 found no schema or evidence errors in the 106 content items (Table 4.2). Reading and Listening are below the original targets because collecting texts from allow-listed sources was postponed.

*Table 4.2 – Content in the app*

| Content Type | Original Target | Verified in App | Notes |
|---|---|---|---|
| Reading passages | 40 | 8 | With questions and verbatim evidence |
| Listening items | 4 | 3 | Synthetic voice (`l_001`–`l_003`) |
| Writing prompts | 10 | 15 | Original Task 2 prompts |
| Speaking prompts | 15 | 30 | Original Part 1 & Part 2 cue cards |
| Vocabulary entries | 50 | 50 | `v_040`–`v_050` LLM-drafted, awaiting human review |

The full test suite (`uv run pytest -q`, 15 December 2026) gave **564 passed, 1 skipped**; the skipped test loads the real embedding model. Because tests replace the LLM and speech model with fakes, they show that the software behaves correctly, not that its grading matches human examiners.

### 4.4 Experimental results

**Retrieval evaluation (`eval_retrieval --compare`).** On 13 December 2026, we evaluated `all-MiniLM-L6-v2` against BM25 over 32 queries spanning the 8 passages (chunks of 50–250 words, 20-word overlap, top 10 chunks inspected; Table 4.3). Selecting 3 chunks uniformly at random yields chance `hit@3 = 0.34`.

*Table 4.3 – Retrieval results; query-type columns show hit@3 / MRR*

| Method | Overall `hit@3` | Overall MRR | Direct (`n=8`) | Paraphrase (`n=8`) | Detail (`n=4`) | Confusable (`n=12`) |
|---|---|---|---|---|---|---|
| MiniLM (`all-MiniLM-L6-v2`) | 1.00 (32/32) | 0.98 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 0.96 |
| BM25 (lexical baseline) | 1.00 (32/32) | 0.98 | 1.00 / 1.00 | 1.00 / 0.94 | 1.00 / 1.00 | 1.00 / 1.00 |

![Figure 4.7 – Retrieval Mean Reciprocal Rank (MRR@10) comparison between MiniLM embeddings and lexical BM25 across query categories](img/retrieval_comparison_paper.png)

Both methods tied overall (`hit@3 = 1.00`, `MRR = 0.98`; Figure 4.7) but failed on different queries. MiniLM ranked the right passage first for a paraphrase (`q10`, motorised pedal bikes for older commuters) that shares few words with the text, where BM25 did not. BM25 was right on `q27` (feeling isolated and sleeping badly), where MiniLM preferred a passage about sleep. The result has two limits: with only 8 distinct passages `hit@3` saturates quickly, and the queries were written by an AI assistant that had read the passages, so the scores are probably optimistic. We cannot conclude that embeddings are better than BM25.

**Grader stability and speech recognition.** On 15 December 2026, grading one AI-written 255-word essay five times with `qwen2.5:7b` returned band `7.0` every time (standard deviation `0.00`), as expected at `temperature=0`. This shows repeatability, not accuracy. `faster-whisper base.en` reached a word error rate (WER) of `1.8%` (9 edits in 507 words) on our three Listening recordings; their clear synthetic voice makes this optimistic for real learners. We report no grading accuracy, because we have no essays or recordings graded by humans. The scripts to measure it (`eval_writing`, `eval_speaking`) are ready.

## 5. Evaluation and conclusion

### 5.1 Objectives evaluation

Table 5.1 compares each objective from Chapter 1 with the evidence in Chapter 4.

*Table 5.1 – Objectives against evidence*

| Objective (Chapter 1) | Evidence (Chapter 4) | Status |
|---|---|---|
| 1. Five working functions + Progress in one UI | `test_demo_flow.py` + 15 Dec live walkthrough (4.2, Figures 4.1–4.6) | **Met** |
| 2. Deterministic rule-based scoring on keyed skills | Reading, Listening, Vocabulary handlers & unit tests (4.2, 4.3) | **Met** |
| 3. Rubric-aligned Writing/Speaking estimates with quote checks | Live run and `564` passing tests (15 Dec); no human-banded benchmark yet (4.2, 4.4) | **Partially met** (implemented, accuracy unmeasured) |
| 4. Semantic passage search measured via `hit@3` and MRR | `eval_retrieval --compare`: `hit@3 = 1.00`, `MRR = 0.98` over 32 queries (4.4) | **Partially met** (ties BM25 on AI-drafted queries) |

### 5.2 Limitations

Seven limitations remain: (1) Writing and Speaking bands are uncalibrated estimates that cannot replace certified IELTS examiners; (2) Speaking excludes phonological Pronunciation scoring; (3) `faster-whisper` transcription mistakes propagate directly into Speaking rubric feedback; (4) the small 8-passage corpus limits semantic search differentiation against lexical BM25; (5) local CPU inference with `qwen2.5:7b` took about 150 s per essay, making cloud or GPU-accelerated endpoints preferable during multi-user practice; (6) user accounts and API rate limiting are absent; and (7) the Windows SAPI speech synthesis licence for demo clips `l_001`–`l_003` remains unverified.

### 5.3 Conclusion and future work

IELTS Coach AI shows that rule-based marking and LLM feedback can work in one practice tool while staying clearly separated. Answers with a key are always scored by rules; LLM feedback is shown only if its format and quotes pass checks, and a failure produces an error instead of an invented band. The main open question is accuracy. The next steps are to collect at least 10 human-graded essays and real learner recordings, have someone who has not read the passages rewrite the retrieval queries, review vocabulary items `v_040`–`v_050`, and add more Reading passages.

### 5.4 Use of AI tools

AI assistants (Claude Code and Google Antigravity) were used to write and test code, draft part of the content, produce figures and screenshots, and draft and edit this report.

## References

[1] Cambridge University Press & Assessment, "How does Write & Improve work?" Accessed: Dec. 15, 2026. [Online]. Available: https://help.writeandimprove.com/en/articles/1104369-how-does-write-improve-work

[2] X. Anguera et al., "ELSA Speech Analyzer: English communication assessment of spontaneous speech," in *Proc. 9th Workshop Speech Lang. Technol. Educ. (SLaTE)*, 2023, pp. 95–96.

[3] British Council, "IELTS Ready." Accessed: Dec. 15, 2026. [Online]. Available: https://takeielts.britishcouncil.org/prepare/ielts-ready

[4] E. B. Page, "The imminence of grading essays by computer," *Phi Delta Kappan*, vol. 47, no. 5, pp. 238–243, Jan. 1966.

[5] Y. Attali and J. Burstein, "Automated essay scoring with e-rater V.2," *J. Technol., Learn., Assess.*, vol. 4, no. 3, Feb. 2006.

[6] A. Mizumoto and M. Eguchi, "Exploring the potential of using an AI language model for automated essay scoring," *Res. Methods Appl. Linguist.*, vol. 2, no. 2, Art. no. 100050, Aug. 2023.

[7] N. Reimers and I. Gurevych, "Sentence-BERT: Sentence embeddings using Siamese BERT-networks," in *Proc. EMNLP-IJCNLP*, 2019, arXiv:1908.10084.

[8] W. Wang et al., "MiniLM: Deep self-attention distillation for task-agnostic compression of pre-trained transformers," in *Adv. Neural Inf. Process. Syst. (NeurIPS)*, 2020, arXiv:2002.10957.

[9] S. Robertson and H. Zaragoza, "The probabilistic relevance framework: BM25 and beyond," *Found. Trends Inf. Retr.*, vol. 3, no. 4, pp. 333–389, 2009.

[10] P. Lewis et al., "Retrieval-augmented generation for knowledge-intensive NLP tasks," in *Adv. Neural Inf. Process. Syst. (NeurIPS)*, 2020, arXiv:2005.11401.

[11] A. Radford et al., "Robust speech recognition via large-scale weak supervision," 2022, arXiv:2212.04356.
