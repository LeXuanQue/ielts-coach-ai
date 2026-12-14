# Marking map: from the IT159 brief to our evidence

This is a checklist, not report text. It maps every marking criterion and every requirement in the
lecturer's brief to the place where we answer it and the evidence we hold, so that nothing the
marker looks for is missing. Update the **Status** column at each checkpoint (dates at the end).

Status: **Done** (evidence exists) · **Partial** (started, gap named) · **Missing** (nothing yet) ·
**Decide** (needs a decision or an answer from the lecturer).

State of the repository on **11 Dec 2026** after merging PRs #27–#43 into `main` (evaluation scripts, BM25 comparison, `preflight`, Listening audio generator, OpenAI-compatible `LLM_PROVIDER`, end-to-end demo flow test, Writing submit UX fix, team docs, eval data rules (#39), Reading licence fix (#40), report word-count helper (#41) and the Speaking grader evaluation (#43)).

## 1. The marking criteria

The brief has five bands: below 50, 50-59, 60-69, 70-79 and 80 or more. It describes no band above
80, so a mark above 80 is the marker's judgement. The aim is to leave no gap against the top
descriptor of every row.

| Part | Marks | Top descriptor (80 or more), paraphrased | Where we answer it | Evidence we need | Status (11 Dec) |
|---|---|---|---|---|---|
| P1 Introduction | 10 | all required information: overview, problem statement, scope, objectives, solution | `REPORT.md` section 1 | numbered, measurable objectives; the case that the system is needed and important (the brief asks for it) | Missing: prompts only, no prose |
| P2 Related work | 20 | all required information; 70-79 asks for analysis and evaluation of applications, tools and techniques | `REPORT.md` section 2 | at least 3 existing applications that we used ourselves, in one comparison table with a verdict each; each technique with its alternative and trade-off; the gap we address | Missing: table empty, no application tried yet. BM25 baseline comparison (`eval_retrieval --compare`, merged in PR #33) provides one technique evaluation |
| P3 Methodology | 30 | all required information, diagrams and solution described clearly | `REPORT.md` section 3 | diagrams exported as images; for every component its input, process, output and why it was chosen; data method and licences | Partial: architecture and Writing/Speaking diagrams drafted; the source of the corpus (`TODO(owner)`) and all prose missing |
| P4 Implementation and results | 30 | the demonstration is perfected; 70-79 needs all five functions implemented | `REPORT.md` section 4, the demo | every function run with the real model and one screenshot each; a table objective to result; three timed rehearsals; backup video | Partial: all five functions, `preflight` (PR #32), and `LLM_PROVIDER=anthropic\|openai` (PR #37) are on `main` and pass with fakes; **not run with a real LLM or Whisper: team decision (11 Dec) that a real-model run is out of scope for the module and goes in future work; demonstrate with the fakes and say so in the report** |
| P5 Evaluation and conclusion | 10 | all evaluations presented exactly, conclusion clear; 70-79 asks that the evaluation matches the analysis exactly | `REPORT.md` section 5 | a measurement for every claim made in P2 and P3; objectives table met or not met; limits; conclusion | Missing: no usable measurement yet |

## 2. Requirements in the brief (not in the table)

| Requirement | Where | Status |
|---|---|---|
| Report of about 2500 words: introduction, related work, implementation, experimental results, conclusion | `REPORT.md`; word-count helper (PR #41) | Decide: ask the lecturer whether tables, references and appendices count. Skeleton only (28 TODOs on 11 Dec) |
| GitHub link in the report | `REPORT.md` section 4 | Partial: the repository is private; give the marker access first |
| Slides prepared with the report and zipped with it | slides | Missing |
| Submit on Blackboard before 23:00 on 18 Dec 2026 (no late window) | schedule | Open |
| 15-minute presentation on 21 Dec 2026, Lab A1.604: share the findings and argue why the system is needed and important | slides, `DEMO.md` | Partial: run sheet in `docs/DEMO.md` (merged in PR #28); the argument is not written |
| A demo program, assessed with the report | `DEMO.md`, `tests/integration/test_demo_flow.py` (PR #29), `preflight` (PR #32), `LLM_PROVIDER` (PR #37) | Partial |
| Confirmation at submission that the work is our own; text-matching is used | report | Decide: write in our own words; check the module's rule on AI tools and declare any use it asks for |

## 3. Objectives: promised, built, measured

The objectives below come from `REPORT.md` section 1. P4 is marked on whether results follow the
introduction, and P5 on whether the evaluation matches the analysis, so each row needs all three
columns filled before submission. **A new objective needs its own measurement, otherwise it lowers
P4 and P5.**

| Objective | Built (P3, P4) | Measured (P5) | Status |
|---|---|---|---|
| 1. Five working functions behind one interface | all five run with a stub model; real model not yet | run each flow with the real model, date and screenshot | Partial |
| 2. Deterministic scoring wherever an answer key exists | rule-based scoring and its tests | test results; Reading, Listening, Vocabulary flows in the demo | Done (cite tests); screenshots missing |
| 3. Rubric feedback for Writing and Speaking, always labelled an estimate | rubric prompts, validated JSON, band computed in code | Writing error against at least 10 human-banded essays (`eval_writing`, `eval_stability`, `eval_asr`, merged in PR #30); Speaking grader evaluation (PR #43); grader stability; word error rate for speech | Out of scope (team decision, 11 Dec): scripts ready, no human-banded essays or recordings. Report the method and the scripts, state the accuracy as unmeasured, list it as future work |
| 4. Find passages by meaning, measured with hit@3 and MRR | chunking, MiniLM, Chroma | `eval_retrieval --compare` (merged in PR #33) on queries written by someone who has **not** read the passages | Partial: first query set is an unreviewed AI draft; its numbers must not be quoted |

## 4. Claims we must not make without evidence

A mismatch between what the report says and what we measured is the fastest way to lose P5.

- That embeddings beat keyword search. On the current query set MiniLM and BM25 tie (hit@3 1.00, MRR
  0.98 for both). Say what a rewritten query set shows.
- That the corpus was crawled, or collected at the size the first plan promised. No crawl has run;
  the corpus is 8 passages, 3 listening items, 50 vocabulary entries. State exactly how it was made.
- That Writing or Speaking bands are accurate. They are estimates and have not been compared with
  examiners. Report the error only if the human-banded essays exist.
- That pronunciation is scored (it is not), or that any band is an official IELTS score.
- A licence statement that contradicts the data. The Reading footer now matches the "original"
  licence field (fixed in PR #40). The voice licence of the Listening audio is still not verified.
- Any number that was not produced by a command we can re-run and cite with its date.

## 5. Checkpoints

| Date | What must be true |
|---|---|
| Sun 13 Dec | code freeze; open pull requests merged or dropped; real-model run of Writing and Speaking done |
| Mon 14 Dec | report draft complete against sections 1 and 2 above |
| Wed 16 Dec | measurements and slides done; every `TODO(measure)` in `REPORT.md` resolved |
| Thu 17 Dec | final read against this map; word count; plagiarism and AI-use declaration; zip |
| Fri 18 Dec | submit before 23:00 |
| 19-20 Dec | timed rehearsals with the backup video |
| Mon 21 Dec | presentation |
