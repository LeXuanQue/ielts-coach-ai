# IELTS Coach AI: an intelligent practice system for the IELTS exam

IT159 Artificial Intelligence, group project report. Team: LeXuanQue (leader), TriRvn, Ignacio.
Repository: https://github.com/LeXuanQue/ielts-coach-ai

<!-- Draft notes (delete before submission):
- Numbers below were produced on 11 Dec 2026 with the commands named next to them.
- Section 2.1 describes each application from its public product description. Before submission one
  team member should try each app and adjust the table to what they saw (add the date tried).
- The retrieval query set was drafted with an AI assistant; if a teammate rewrites it, re-run
  eval_retrieval --compare and replace the numbers in 4.4.
- Declare AI-tool use if the module rule asks for it.
- Check the length with: python -m ielts_coach.scripts.report_wordcount -->

## 1. Introduction

### 1.1 Overview

IELTS is taken by millions of candidates a year, and a band score decides admission, visas and jobs. The test has four skills: Reading, Listening, Writing and Speaking. IELTS Coach AI is a practice application that covers all four, adds a Vocabulary trainer, and tracks the learner's progress. It combines three AI techniques: semantic retrieval over a passage corpus, large-language-model (LLM) grading against the official public band descriptors, and automatic speech recognition (ASR).

### 1.2 Problem statement

A learner who practises alone gets feedback easily only where an answer key exists. Reading and Listening answers can be checked against a key, but Writing and Speaking are open-ended: there is no single correct essay, and spoken answers must first be turned into text before anything can be said about them. Human tutors close this gap but are expensive and not available at the moment of practice. General chatbots are available, but they give scores with no fixed rubric, can invent errors that are not in the learner's text, and present guesses as if they were official bands. The problem is therefore to give immediate, rubric-based and honest feedback on all four skills, while using AI only where a rule cannot do the job.

### 1.3 Why it is needed

Feedback is what turns practice into progress, yet the skills where learners most need it, Writing and Speaking, are those where self-study tools give the least. A system that scores keyed answers exactly and gives structured, quote-backed estimates for open answers lets a learner practise every day without booking a tutor, and see which skill to work on next.

### 1.4 Scope

In scope: Reading and Listening with keyed questions, a Vocabulary quiz, Writing Task 2, Speaking Parts 1 and 2, and a progress view. Out of scope: Writing Task 1, Speaking Part 3, pronunciation scoring, and user accounts.

### 1.5 Objectives

1. Provide five working functions (Reading, Listening, Writing, Speaking, Vocabulary) behind one interface.
2. Score deterministically, by rule, wherever an answer key exists.
3. Give rubric-based feedback for Writing and Speaking, always labelled as an estimate.
4. Find passages by meaning, and measure retrieval quality with hit@3 and MRR.

### 1.6 Solution

A FastAPI backend serves a Streamlit interface. Passages are split into sentence-aligned chunks, embedded with MiniLM and stored in ChromaDB, so learners can search by topic in their own words. Keyed answers are scored by code. Essays and transcribed speech are sent to an LLM with a fixed rubric; the model returns criterion bands with quotations from the learner's text, which code validates before computing the overall band.

## 2. Related work

### 2.1 Existing applications

| Application | Skills covered | How feedback is produced | Strength | Gap |
|---|---|---|---|---|
| Write & Improve (Cambridge) | Writing | automated essay scoring trained on learner essays; CEFR level and highlighted sentences | trained on real learner data, immediate | no IELTS band per criterion, no Reading, Listening or Speaking |
| ELSA Speak | Speaking (pronunciation) | speech recognition and phoneme-level scoring | detailed pronunciation feedback | little on coherence, vocabulary or grammar of the answer; no Writing or Reading |
| Official IELTS practice materials (British Council, IDP) | all four skills | answer keys; sample Writing and Speaking answers with examiner comments | authentic material, exact keys | no feedback on the learner's own essay or speech |
| General chatbot used as a tutor (e.g. ChatGPT) | Writing, Speaking by text | free-form LLM response | flexible, explains well | no fixed rubric, scores vary between runs, can quote errors that are not in the text, no progress tracking |

Table: Table 1. Existing applications compared

**Analysis.** The reviewed tools split into two groups. Keyed practice materials are exact but silent on open answers. AI tools give feedback on open answers but each covers one skill (Write & Improve, ELSA) or none in a controlled way (a chatbot). To our knowledge, none of them combines exact scoring for keyed skills with rubric-constrained, verifiable feedback for open skills in one place.

### 2.2 Techniques

**Automated essay scoring.** Early systems such as PEG (Page, 1966) and e-rater (Attali and Burstein, 2006) predict a score from surface features and need large sets of human-scored essays per prompt. LLMs can grade from a rubric without training data; Mizumoto and Eguchi (2023) found GPT-based scores correlated with human ratings but not closely enough to replace them. We follow that finding: an LLM grades, but its band is labelled an estimate. *Alternative:* a trained regression model; rejected because we have no human-scored IELTS corpus.

**Sentence embeddings and semantic retrieval.** Sentence-BERT (Reimers and Gurevych, 2019) produces vectors whose cosine similarity reflects meaning; MiniLM (Wang et al., 2020) distils such a model to 22 M parameters, so it runs on a laptop CPU. *Alternative:* BM25 keyword ranking (Robertson and Zaragoza, 2009), which is cheaper but misses paraphrases. We implemented both and compared them (section 4.4).

**Retrieval-augmented generation.** Lewis et al. (2020) ground model output in retrieved text. In our system retrieval serves the learner directly, and question generation is grounded in the passage with a verbatim-evidence check; Writing and Speaking grading receive the learner text and the rubric, not retrieved passages.

**Speech recognition.** Whisper (Radford et al., 2022) is robust to accents and noise; faster-whisper re-implements it with CTranslate2 for CPU speed and returns word timestamps, which we use for fluency metrics. *Alternative:* a cloud ASR API; rejected to keep audio on the learner's machine.

### 2.3 Gap and position

The gap is integration with honesty: one tool that scores keyed skills exactly, gives open skills rubric-bound feedback whose quotations are checked against the learner's text, and states that LLM bands are estimates. This project addresses that gap; it does not claim to grade more accurately than existing scorers.

## 3. Methodology

### 3.1 Architecture

![Figure 1. Architecture of IELTS Coach AI](img/architecture.png)

The Streamlit UI calls a FastAPI backend. One group of routes serves passages, questions, scoring, vocabulary, listening and learner progress; it uses the RAG core and SQLite. The Writing and Speaking routes call the LLM and, for Speaking, faster-whisper. The LLM provider is configurable (`LLM_PROVIDER=anthropic` or any OpenAI-compatible API).

### 3.2 Design principles

1. Skills with ground truth (Reading, Listening, Vocabulary) are scored by rules, never by an LLM: rules are exact, free and repeatable.
2. Skills without ground truth (Writing, Speaking) are graded by an LLM against a fixed rubric, and every arithmetic step is done in code.
3. An LLM band is never presented as an official IELTS score.

### 3.3 Data

All content is original text written for the project in 2026, stored as JSON and validated against a Pydantic schema before ingestion; passages, listening items and prompts carry `source` and `license` fields. Official IELTS material and NonCommercial sources were excluded (`docs/DATA_SOURCES.md`). The corpus holds 8 Reading passages, 3 Listening items with generated audio, 15 Writing Task 2 prompts, 30 Speaking prompts and 50 vocabulary entries.

### 3.4 Retrieval

| Step | Input | Process | Output |
|---|---|---|---|
| Chunk | passage | split into whole sentences; merge short paragraphs; split long ones with a sentence overlap (50–250 words, overlap up to 20) | chunks with passage id |
| Embed | chunk text | `all-MiniLM-L6-v2`, 384 dimensions | vector |
| Store | vectors, metadata | ChromaDB, cosine distance | collection |
| Retrieve | learner query, optional topic and difficulty | embed the query with the same model, filter, rank; `score = 1 − distance` | top-k chunks |

Table: Table 2. Retrieval pipeline

Sentence-aligned chunks keep each result readable, and the overlap keeps an idea that crosses a boundary findable.

### 3.5 Question generation and rule-based scoring

Questions are generated offline by the LLM from a passage. Each must quote one sentence of evidence (except NOT GIVEN answers, which have none), and a question whose evidence does not appear verbatim in the passage is rejected. This guards against answers the text does not support. Learner answers are compared with the stored key and its accepted variants after normalisation: lower case, collapsed whitespace and no trailing punctuation, so formatting never decides whether an answer is right. Fill-in-the-blank answers also respect the word limit in the question ("NO MORE THAN TWO WORDS"). Because IELTS penalises spelling, a single-word answer one edit away from the key (Levenshtein distance 1) is still marked wrong, but labelled as a spelling error rather than a wrong answer. The error type is shown with the result and stored in SQLite. The Progress page shows accuracy by module, skill and question type, and the trend of the Writing and Speaking estimates.

### 3.6 Writing and Speaking feedback

![Figure 2. Writing and Speaking grading sequence](img/writing-speaking-sequence.png)

For Speaking, faster-whisper transcribes the recording with word timestamps, and code computes fluency metrics: duration, words per minute, number and length of pauses, filler words and type-token ratio. These measurements are passed to the LLM with the transcript, so fluency feedback rests on measured numbers rather than on the model's impression of a text. The learner text is placed in the prompt as delimited data, which lowers the risk that instructions inside it are followed. The LLM returns JSON with a band and supporting quotations for each criterion: four for Writing (Task Response, Coherence and Cohesion, Lexical Resource, Grammatical Range and Accuracy) and three for Speaking (Fluency and Coherence, Lexical Resource, Grammatical Range and Accuracy; pronunciation is not scored, because a transcript cannot show it). Code validates the JSON, checks that every quotation occurs in the learner text, retries once on failure, and computes the overall band as `floor(mean × 2 + 0.5) / 2`, the IELTS rounding rule. The model is never asked for the overall band, because LLMs are unreliable at arithmetic and the rule is fixed.

Current Claude models do not accept a temperature setting, so grades can vary between runs. A fixed rubric and strict validation with one retry constrain the output. The Writing grader can also grade an essay several times and keep the median band of each criterion; the application currently uses a single sample to limit cost and waiting time. Every result is labelled as an AI estimate, not an official IELTS score.

## 4. Implementation and results

### 4.1 Stack

Python 3.11, FastAPI, Pydantic v2, SQLite, ChromaDB, sentence-transformers (`all-MiniLM-L6-v2`), Anthropic SDK and an OpenAI-compatible client, faster-whisper (`base.en`), Streamlit. Quality is enforced in GitHub Actions with pytest, ruff and mypy; the LLM and ASR are replaced by test doubles, so CI needs no key.

### 4.2 The five functions

| Function | What the learner does | Scoring |
|---|---|---|
| Reading | searches by meaning or topic, reads, answers questions | rules |
| Vocabulary | takes a quiz | rules |
| Listening | plays audio, answers, sees the transcript after submitting | rules |
| Writing | picks a Task 2 prompt, writes, receives criterion feedback | LLM + code |
| Speaking | records an answer, receives transcript, fluency metrics and feedback | ASR + LLM + code |

Table: Table 3. The five functions

All five are implemented on `main`. The backend exposes one route group per function plus learner profiles and progress; the interface has one Streamlit page per function. Writing and Speaking requests that fail after the retry return HTTP 502 or 503 with a clear message instead of a made-up result. The LLM backend is switched with environment variables only, so the same code runs with Anthropic or any OpenAI-compatible service (Gemini, Groq, a local Ollama). An end-to-end test (`tests/integration/test_demo_flow.py`) runs the demo flow through the interface and the API with stand-in AI components, and a `preflight` script checks data, collections, audio, model settings and cached models before a demo.

### 4.3 Test results

Run on 11 Dec 2026 with `python -m pytest`: **555 tests passed, 1 skipped** (a slow embedding test). Data validation (`python -m ielts_coach.scripts.validate_data`): all 107 items valid, 0 errors.

### 4.4 Experimental results: retrieval

hit@3 is the share of queries whose correct passage appears in the first three chunks; MRR is the mean of 1/rank of the first correct chunk within the top ten. Command: `python -m ielts_coach.scripts.eval_retrieval --compare`, 11 Dec 2026, 32 queries over 8 passages.

| Method | hit@3 | MRR |
|---|---|---|
| Embeddings (MiniLM) | 1.00 | 0.98 |
| BM25 | 1.00 | 0.98 |

Table: Table 4. Retrieval results overall

| Query kind | n | Embeddings hit@3 / MRR | BM25 hit@3 / MRR |
|---|---|---|---|
| direct | 8 | 1.00 / 1.00 | 1.00 / 1.00 |
| detail | 4 | 1.00 / 1.00 | 1.00 / 1.00 |
| paraphrase | 8 | 1.00 / 1.00 | 1.00 / 0.94 |
| confusable | 12 | 1.00 / 0.96 | 1.00 / 1.00 |

Table: Table 5. Retrieval results by query kind

Both methods tie overall. Embeddings rank every paraphrase query first, where BM25 misranks one (q10); BM25 does better on confusable queries, where embeddings place one (q27) second behind a passage on a similar topic. With eight passages on distinct topics hit@3 saturates, so MRR and the per-kind split are the informative figures. The query set was drafted with an AI assistant, not by someone unfamiliar with the passages, so the results may be optimistic.

### 4.5 Writing and Speaking

The grading pipeline, validation, quote check, retry and band arithmetic are covered by unit and integration tests with a stand-in model. They have not yet been run with a real LLM or Whisper, so these tests show that the software works, not that the feedback is good. Evaluation scripts are implemented for accuracy against human bands (`eval_writing`, `eval_speaking`), stability over repeated grading (`eval_stability`) and ASR word error rate (`eval_asr`). Running them needs human-banded essays and transcribed recordings, which we did not collect; they are listed as future work, and no accuracy figure is claimed.

## 5. Evaluation and conclusion

| Objective | Evidence | Met? |
|---|---|---|
| 1. Five working functions | 4.2, end-to-end test, 555 passing tests | Met in software tests; Writing and Speaking not yet run with real models |
| 2. Rule-based scoring where a key exists | 3.5, 4.3 | Met |
| 3. Rubric feedback labelled an estimate | 3.6, 4.5 | Partly: implemented and tested with a stand-in model; feedback quality not measured |
| 4. Retrieval by meaning, measured | 4.4 | Met: hit@3 1.00, MRR 0.98; no advantage over BM25 on this corpus |

Table: Table 6. Objectives and evidence

**Analysis.** The system meets objectives 2 and 4 in full and objectives 1 and 3 at the level of software tests. Its central design choice, rules where a key exists and checked LLM output where it does not, is visible in every flow. The retrieval experiment does not support the claim that embeddings beat keyword search here: on a small corpus with distinct topics, both are near ceiling, and each wins on a different kind of query. A larger corpus with overlapping topics is needed to separate them.

**Limits.** Writing and Speaking were tested with stand-in models only. Their bands are estimates not validated against examiners; pronunciation is not scored; ASR errors pass into the feedback; the corpus is small; there are no accounts or rate limits; the licence of the synthetic Listening voice is not yet verified.

**Conclusion.** IELTS Coach AI combines exact scoring for keyed IELTS skills with a structured, quote-checked grading pipeline for open ones, and tells the learner which is which. Future work: run Writing and Speaking with real models, measure grader accuracy and stability against human-banded essays, measure ASR word error rate, grow the corpus and query set, and add Writing Task 1 and Speaking Part 3.

## References

- Attali, Y. and Burstein, J. (2006). Automated essay scoring with e-rater V.2. *Journal of Technology, Learning, and Assessment*, 4(3).
- Lewis, P. et al. (2020). Retrieval-augmented generation for knowledge-intensive NLP tasks. *NeurIPS*. arXiv:2005.11401.
- Mizumoto, A. and Eguchi, M. (2023). Exploring the potential of using an AI language model for automated essay scoring. *Research Methods in Applied Linguistics*, 2(2), 100050.
- Page, E. B. (1966). The imminence of grading essays by computer. *Phi Delta Kappan*, 47(5), 238–243.
- Radford, A. et al. (2022). Robust speech recognition via large-scale weak supervision. arXiv:2212.04356.
- Reimers, N. and Gurevych, I. (2019). Sentence-BERT: sentence embeddings using Siamese BERT-networks. *EMNLP*. arXiv:1908.10084.
- Robertson, S. and Zaragoza, H. (2009). The probabilistic relevance framework: BM25 and beyond. *Foundations and Trends in Information Retrieval*, 3(4), 333–389.
- Wang, W. et al. (2020). MiniLM: deep self-attention distillation for task-agnostic compression of pre-trained transformers. *NeurIPS*. arXiv:2002.10957.
- Cambridge English. Write & Improve. https://writeandimprove.com
- ELSA Corp. ELSA Speak. https://elsaspeak.com
- IELTS (British Council, IDP, Cambridge). Official practice materials. https://ielts.org
