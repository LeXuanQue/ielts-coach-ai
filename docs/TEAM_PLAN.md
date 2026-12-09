# Team plan: 9 to 21 December 2026

Replaces the week 4 and week 5 tables in `ROADMAP.md`, which predate the real deadline. Dates are
fixed by the brief: submit on Blackboard **before 23:00 Fri 18 Dec**, present **Mon 21 Dec**
(Lab A1.604). What each task must prove is in `MARKING_MAP.md`.

Roles: **A** leader (`LeXuanQue`), **B** `TriRvn`, **C** `Ignacio`, **Anti** = A's AI coding tool.
B has been silent since 16 Nov, so every B task has a fallback owner. The plan must still work if B
never answers.

## Ground rules

1. **People write the report and the slides.** Anti and other AI tools may write code, tests, scripts
   and checklists, but not report prose. The report is declared as our own work and is checked for
   text matching. Check the module's rule on AI tools first (task A1).
2. **Every number comes from a command we can re-run**, written down with its date. No estimates.
3. **No new features after Sun 13 Dec.** After that only bug fixes and measurements.
4. A task is done when its evidence exists (a file, a screenshot, a table), not when it was started.

## Decision gates

| Gate | Rule |
|---|---|
| Fri 11 Dec | If B has not answered, A gives B's tasks to C and Anti (marked "B, else ..." below). |
| Sun 13 Dec | Code freeze. Open PRs are merged or dropped. |
| Wed 16 Dec | Measurements and slides frozen. A missing number becomes a stated limit, not a guess. |
| Fri 18 Dec 18:00 | Submit. The brief's deadline is 23:00; the five hours are for upload problems. |

## Day by day

| Date | Who | Task | Done when |
|---|---|---|---|
| **Wed 9** | Anti | Merge PRs 29 to 35 in order; check main is green | main CI success, about 505 tests pass |
| | A | A1: ask the lecturer (1) the module's rule on AI tools and what to declare, (2) whether tables, references and appendices count in 2500 words, (3) the marker's access to the private repo | answers saved in `MARKING_MAP.md` section 2 |
| | A | A2: put `ANTHROPIC_API_KEY` in `.env`; install `faster-whisper` and download the Whisper model (about 140 MB) | `python -m ielts_coach.scripts.preflight` shows no FAIL |
| | C | C1: collect at least 10 Writing Task 2 essays and have each given a band by a person who is not the author and not an LLM; note who banded them | `data/eval/writing_essays.json` (not committed) |
| | C | C2: record at least 5 spoken answers and type exactly what was said | `data/eval/audio/` with a `.txt` per recording (not committed) |
| | A | Message B once: in or out, and which of B1 to B3 | answer by Fri 11 |
| **Thu 10** | A | A3: run Writing and Speaking with the real model and microphone; save one screenshot of each of the five functions | 5 screenshots; failures listed |
| | A | A4: choose and fix the Reading footer licence text (it says "CC BY 4.0", the data says "original") | one consistent licence statement |
| | C | C3: use two existing IELTS practice apps and note what each does and lacks (P2 evidence) | notes with app names, dates, 3 strengths and 3 gaps each |
| | A | A5: use a third existing app for the same notes | same |
| | B, else C | B1: write at least 20 retrieval queries without reading the passages | `data/eval/retrieval_queries.json` replaced |
| | B, else C | B2: review vocabulary v_040 to v_050 for correctness | reviewed, edits merged |
| | Anti | Fix any bug that A3 finds, one PR per bug | PRs green |
| **Fri 11** | C | C4: run `eval_writing`, `eval_stability --all`, `eval_asr` | three tables saved with the date |
| | A | A6: run `eval_retrieval --compare` on the new queries | table saved with the date |
| | B, else A | B3: confirm the README runs from zero on a clean machine in under 15 minutes | one note with the steps that failed |
| | A | Gate: decide about B | B's tasks reassigned or confirmed |
| **Sat 12** | A | A7: write P3 (methodology, about 750 words) from `REPORT.md` section 3; export the diagrams as images | prose and figures |
| | C | C5: write P2 (related work, about 500 words) from C3 and A5 | prose, comparison table filled |
| **Sun 13** | A | A8: write P1 (about 250 words), with numbered, measurable objectives | prose |
| | C | C6: write P4 (about 750 words) with the five-function table and section 4.4 results | prose, numbers from C4 and A6 |
| | Anti | Final bug fixes only; run the full suite and preflight; tag the code-freeze commit | tag `submission-candidate` pushed |
| **Mon 14** | A | A9: write P5 (about 250 words): every objective met or not met, with the number | prose |
| | All | Draft of every section exists | all `TODO(write)` gone |
| **Tue 15** | All | Peer read: each person reads someone else's section against `MARKING_MAP.md` section 1 | list of gaps |
| | A | Count words; check that every claim in section 4 of the map has a measurement | word count and checklist |
| **Wed 16** | A | Slides, 15 minutes: about 10 slides (problem, related work, method, demo, results, limits, conclusion) | slide file |
| | C | Fill every `TODO(measure)`; unresolved ones become a stated limit | no `TODO` left |
| **Thu 17** | All | Final read; references checked at their source; own-work declaration; zip report and slides; open the zip to test it | zip opens, file names right |
| **Fri 18** | A | Upload to Blackboard by 18:00, then confirm the submission page | confirmation saved |
| **Sat 19** | All | First timed rehearsal with the live demo | time, and what went wrong |
| **Sun 20** | All | Second and third rehearsals; record a backup demo video; run preflight on the demo machine | video file, preflight clean |
| **Mon 21** | All | Present. Bring the video, the screenshots and a laptop with the app already running | |

## Who writes what

| Part | Marks | Writer | Reviewer |
|---|---|---|---|
| P1 Introduction | 10 | A | C |
| P2 Related work | 20 | C | A |
| P3 Methodology | 30 | A | C |
| P4 Implementation and results | 30 | C | A |
| P5 Evaluation and conclusion | 10 | A | C |

P3 and P4 carry 60 of 100 marks, so both writers read each other's part, not only their own.

## What Anti can and cannot do

- **Can:** fix bugs found in A3, run the full suite, polish scripts and tests, keep `MARKING_MAP.md`
  statuses current, build the zip layout, and check the word count.
- **Cannot:** write report or slide text, band essays, record audio, or run the real Anthropic and
  Whisper models for results without A's key and approval.

## If we fall behind: cut in this order

1. The personalised study recommendations feature (not started; do not start it).
2. Re-recording the Listening audio with another voice.
3. The multi-essay stability run: report one essay and say so.
4. Section 4.3 detail: keep the counts, drop the topic breakdown.

Never cut: the real-model run (A3), the measurements of what the report claims (section 4 of the
map), the timed rehearsals, and the submission buffer.
