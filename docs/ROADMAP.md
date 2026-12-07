# ROADMAP — IELTS Coach AI (4 skills) · 5 weeks · 3 people

> This is a **proposal**. It extends the MVP scope in `docs/SPEC.md` §2 (originally Reading + Vocab only) to all four IELTS skills.
> Per the SPEC (header and §10.1), any change to §5–§8 needs an issue and leader approval. Section 7 ("SPEC changes needing approval") lists them.

**Assumptions (correct them if wrong):** the plan was written on Monday 16 Nov 2026. Per the module brief, submission is **before 23:00 on Friday 18 Dec 2026** and the presentation is **Monday 21 Dec 2026**. The team is 3 people; roles A–C below are labels, not names (the repo currently has the owner plus 2 collaborators, `Ignaciol0` and `TriRvn`). Deliverable = code + 2500-word report + slides + demo.

---

## 1. Principles for finishing on time

1. **A thin slice of all four skills first, polish later.** By the end of week 3 every skill must have a working UI flow (happy path). From week 4 on there are only fixes, measurement and report writing.
2. **Scoring depends on the kind of task.**
   - Tasks with a correct answer (Reading, Listening, Vocab): rule-based scoring as in SPEC §8, no LLM.
   - Tasks without one (Writing, Speaking): rubric-based LLM scoring, always labelled **"estimate"**, with schema validation. This is a deliberate exception to the SPEC's "the LLM does not grade" and must be recorded in SPEC v2.
3. **Data is self-crawled, but only from sources whose licence allows reuse** (section 3). SPEC §10.7 still holds: no copyrighted IELTS books or tests, and the `source` field is mandatory.
4. **Split work by directory** to keep merge conflicts low. Small PRs (< ~300 lines), conventional commits, CI green before review. Each person builds the Streamlit pages for their own skills; there is no separate UI role.

## 2. Roles and owned directories

| Role | Responsible for | Main directories |
|---|---|---|
| **A — Leader** | RAG core (`chunk_passage`, `retrieve`), Reading/Vocab/Listening backend, learner progress, SPEC v2, PR review, integration, report, slides, demo; Listening and Progress pages | `rag/`, `scoring/`, `docs/`, `api/routes/` (passages, questions, score, vocab, listening, learners) |
| **B — Data & content** | Crawler, cleaning, labelling, data QA, Listening audio, Speaking/Writing prompts, Vocab growth, README; Streamlit skeleton + Reading and Vocab pages | `crawler/` (new), `data/`, `scripts/`, `ui/` (skeleton, Reading, Vocab) |
| **C — Backend/AI** | Writing and Speaking (backend + pages), schemas and DB tables, LLM rubric, ASR | `generation/`, `writing/` and `speaking/` (new), `db/`, `schemas.py`, `api/routes/` (writing, speaking), `ui/` (Writing, Speaking) |

Note: changes to `schemas.py` and `db/` need A's review because every role depends on them. With 3 people the scope has been trimmed: Speaking covers Parts 1–2 only (Part 3 is a stretch goal) and the data targets are slightly lower (see section 5).

## 3. Data crawl strategy (sources chosen; each source's ToS must be re-checked)

> This is not legal advice. Before crawling any source: read its terms, check `robots.txt`, prefer an official API, and record the licence in `docs/DATA_SOURCES.md`.

| Source | Used for | Licence (read from the official page on 16 Nov 2026; whoever adds the source must re-read it) | Notes |
|---|---|---|---|
| Wikipedia (MediaWiki API) | Reading band 6–8, Writing prompt ideas | CC BY-SA 4.0 (and GFDL) | Attribution required; adaptations stay CC BY-SA; text only, no images |
| Wikinews | News-style Reading | CC BY 4.0 (after 16 Dec 2024), CC BY 2.5 (2005 to 2024) | Attribution required; `CC-BY-2.5` must be added to the allowed-licence list (SPEC v2); small volume |
| VOA Learning English | Listening (audio + transcript), Reading band 5–6 | Public domain for content VOA produced itself | Exclude items sourced from AP/Reuters/AFP or other third-party material; credit VOA; simplified level, does not cover band 7–8 |
| Self-written / team-recorded material | Higher-band Listening, Writing/Speaking prompts | Owned by the team | Use when external sources are not enough; write from a topic list, never copy from an item bank |

Candidates not yet approved: Simple English Wikipedia, PLOS (CC BY 4.0, text may be too hard), NASA (licence of the text unclear). Details and the verification log: `docs/DATA_SOURCES.md`.

**Avoid:** OpenStax (CC BY-NC-SA 4.0, non-commercial; an earlier draft of this document wrongly said CC BY), TED (CC BY-NC-ND, no derivatives and no scraping), IELTS books/tests, Cambridge, British Council, IDP, BBC, commercial news sites, and any site whose ToS forbids crawling.

**Consequence:** with OpenStax excluded, Reading band 7–8 comes mainly from Wikipedia and self-written texts; this is the weakest part of the data. The leader decided on 2026-11-25 that NonCommercial sources stay excluded, also for the coursework demo (see `docs/DATA_SOURCES.md` section 8).

**Crawler pipeline (B builds it, reusing most of the existing code):**
`fetch (robots + rate limit + raw cache) → clean → deduplicate → check licence → tag topic/difficulty → generate questions (generation/ with evidence check) → human review → validate_data → ingest`

- Tagging `difficulty`: combine a readability measure (for example Flesch–Kincaid, word frequency) with an LLM; **accuracy is unverified**, so check by hand on ~20 samples in week 2.
- Each team member reviews ~10 passages/questions by hand (anti-hallucination, per the evidence rule in SPEC §9).
- Listening audio: prefer VOA (if the licence is confirmed) or team recordings. Local TTS (Piper/Kokoro) is a fallback whose model licence must be verified. Avoid unofficial TTS services.

## 4. Minimum for each skill (what "done" means)

| Skill | Minimum for the demo |
|---|---|
| **Reading** | pick a topic → read the passage → answer → rule-based scoring → explanation (backend exists; needs RAG core + UI) |
| **Vocab** | multiple-choice quiz by topic/band (backend exists; needs UI + more words) |
| **Listening** | play audio → fill_blank/MCQ questions generated from the transcript → rule-based scoring as in Reading |
| **Writing** | Task 2 prompt → type the essay, word count, timer → LLM rubric (TR, CC, LR, GRA) → estimated band + feedback + history |
| **Speaking** | Part 1/2 prompt (Part 3 is a stretch goal) → record → ASR (faster-whisper) → fluency metrics (speech rate, pauses, filler words) + LLM rubric on the transcript |

Honest limits: **pronunciation is not scored** in this version, only approximate hints; Writing Task 1 (charts) is a stretch goal.

## 5. Weekly plan

> **Re-dated on 25 Nov 2026** because Week 1 slipped, and **on 7 Dec 2026** to the dates in the module brief. The team Google Doc is the single source of truth for deadlines; this section keeps who-does-what. Gates: **catch-up Sun 29 Nov** (the Week 1 gate, plus schemas and `/writing/submit` merged), **feature freeze Sun 6 Dec** (Week 2 and Week 3 work), **code freeze Sun 13 Dec**; report draft Mon 14 Dec, final results and slides Wed 16 Dec, submit Thu 17 Dec (hard deadline before 23:00 on Fri 18 Dec), presentation Mon 21 Dec.

Data targets for a 3-person team (lowered on 25 Nov 2026): Reading ≥ 40 passages ingested (≥ 20 reviewed by hand), Listening ≥ 4, Writing ≥ 10 prompts, Speaking ≥ 15 prompts (Parts 1–2), Vocab ≥ 50 entries.

### Week 1 (16–22 Nov) — Foundations and contracts
| Who | Work | Done when |
|---|---|---|
| A | Finish `chunk_passage`, then `retrieve`; SPEC v2 merged; manage milestone + issues W1–W4 | `needs_rag_core` tests green; SPEC v2 approved **before Wed 18 Nov** so the other roles can work in parallel |
| B | Crawler skeleton (robots, rate limit, cache, licence field); sign off `docs/DATA_SOURCES.md`; first sources (Wikipedia API + VOA Learning English); Streamlit skeleton with 5 pages + Reading flow calling the API | ≥ 30 clean documents, each with `source` + licence; `uv run streamlit run ui/app.py` works |
| C | Schemas + DB tables for Writing/Listening/Speaking (A reviews); Writing rubric prompt v1; `POST /writing/submit` with a mocked LLM | tests green; invalid JSON is retried once, then returns 502 |

**Gate (re-dated from 22 Nov to the catch-up gate on Sunday 29 Nov):** CI green, SPEC v2 merged, RAG core done, ≥ 30 clean crawled documents, UI shows the Reading flow.

### Week 2 (23–29 Nov) — Data at scale + Writing/Listening core
| Who | Work | Done when |
|---|---|---|
| A | Ingest real data; real `/passages/search`; Listening backend (ingest, `/listening/*`, rule-based scoring) on top of C's tables | passages can be found by topic/difficulty/free-text query; `/listening/*` has tests |
| B | Crawl Reading candidates + Listening audio/transcripts; generate questions + evidence check; the team splits hand review; finish the Reading + Vocab pages | ≥ 40 passages ingested, ≥ 20 reviewed by hand; ≥ 4 Listening items |
| C | Writing end-to-end + history; Writing page (textarea, word count, timer, feedback view) | `/writing/*` has tests, LLM always mocked in CI; Writing demo from the UI |

**Gate (merged into the feature freeze, 6 Dec):** demo Reading + Vocab + Writing from the UI, ≥ 40 passages in Chroma, Listening backend returns audio + questions.

### Week 3 (30 Nov–6 Dec) — Speaking, Listening UI, progress
| Who | Work | Done when |
|---|---|---|
| A | Listening page (audio player); `GET /learners/{id}/progress` across modules + Progress page; review | Listening + Progress pages work |
| B | Gap-filling crawl for under-represented topics; Speaking Part 1/2 prompt set (≥ 15) and ≥ 10 Writing prompts (self-written); grow Vocab to ≥ 50 from the corpus | balanced topic/difficulty distribution |
| C | Speaking: accept an audio file, faster-whisper, fluency metrics, LLM rubric; Speaking page (recorder, Part 2 timer: 1 minute prep + 2 minutes speaking) | `POST /speaking/submit` runs on a real machine with a sample recording |

**Gate (Sunday 6 Dec) = FEATURE FREEZE:** every skill has a working UI flow. From here only fixes. If a skill is behind, cut using section 6 instead of moving the milestone.

### Week 4 (7–13 Dec) — Integration, evaluation, hardening
| Who | Work | Done when |
|---|---|---|
| A | Merge PR #21 by Wed 9 Dec; 20-query retrieval eval set with real hit@3/MRR (optional if time allows: tune chunk size/overlap) | PR #21 is in main; numbers are measured |
| B | Data cleanup, final licence check, source table for the report; README that runs from zero in < 15 minutes | `DATA_SOURCES.md` complete; README tried on a clean machine |
| C | Sanity check of Writing scoring (against ≥ 10 essays with a human-assigned band, if available) and ASR (WER on a few samples); logging, friendly error messages | honest numbers, limits stated |
| Whole team | Run all five skills for real and fix bugs, 10–13 Dec (bug bash Thu 10 Dec) | every skill verified in the demo setup |

**Gate (Sunday 13 Dec) = CODE FREEZE.**

### Week 5 (14–21 Dec) — Report, submission, presentation
| Who | Work | Done when |
|---|---|---|
| A | Report (draft of every section, P1–P5, by Mon 14 Dec); slides; demo script; backup demo video | final results and slides by Wed 16 Dec |
| Whole team | Submit report and slides; rehearse the demo | submitted; two rehearsals done |

**Milestones:** submit Thu 17 Dec (hard deadline before 23:00 on Fri 18 Dec, no late window) · demo rehearsals 19–20 Dec · **presentation Mon 21 Dec**.

## 6. If we fall behind: cut in this order

1. Writing Task 1 (charts) · 2. Review recommendations based on repeated mistakes · 3. Speaking Part 3 (already a stretch goal) and approximate pronunciation metrics · 4. Multi-section Listening (keep one format) · 5. UI polish.

**Do not cut:** crawler + data, rule-based scoring, the evidence check, data licensing.

## 7. SPEC changes needing approval (SPEC v2)

- **§2:** bring Writing, Listening and Speaking into scope; drop "Any LLM-based grading" for Writing/Speaking, keep it for Reading/Listening/Vocab.
- **§3:** add `faster-whisper` (ASR) and a crawler library (httpx + trafilatura or equivalent, to be chosen).
- **§6:** add data contracts for `listening_item` (audio, transcript, questions), `writing_prompt`/`writing_submission`, `speaking_prompt`/`speaking_attempt`; widen `module` in `attempts` to `reading | vocab | listening | writing | speaking`.
- **§7:** add `GET /listening/items`, `POST /writing/submit`, `GET /writing/prompts`, `GET /speaking/prompts`, `POST /speaking/submit`; extend `/score` for `module="listening"`.
- **§8:** add Writing/Speaking rubrics (four criteria, scale 0–9, step 0.5) and the rule "return JSON, validated, labelled as an estimate".
- **§10.7 (and the matching sentence in the README):** it currently says passages must be "original, self-written". Crawling from CC/public-domain sources contradicts that, so it must become "self-written **or** under a licence that allows reuse, with the source and licence recorded in `source`". If it is not changed, the team would break its own rule.
- **§1–§2:** 3-person team (A/B/C), Speaking limited to Parts 1–2.
- **§11:** replace the phase list with the weekly milestones above.

## 8. Main risks

| Risk | Mitigation |
|---|---|
| Scope too large for the schedule and 3 people | thin slice + cut list (section 6) + a gate at the end of each week; Speaking Parts 1–2 only; data targets already lowered |
| Copyrighted data / ToS that forbids crawling | use only the sources in the section 3 table; verify each source before crawling; record the licence |
| LLM grading of Writing/Speaking is biased and unstable | "estimate" label; run several times and take the median; compare against samples with human-assigned scores; state this in the report |
| API cost/quota | cache by `(passage_id, prompt_version)` as in SPEC §9; mock in CI; each person uses their own key, never committed |
| ASR slow on CPU | small model (base/small), short files; try it early in week 3 |
| Merge conflicts between 3 people | ownership by directory (section 2), CODEOWNERS, small PRs, rebase daily |
| One person ill or busy (only 3 people, no spare) | every role has a cross-reviewer; A owns the data contracts; cut scope early per section 6, do not wait for week 4 |

## 9. Team rhythm

- 15-minute stand-up every day (yesterday / today / blockers).
- Internal demo every Sunday against that week's gate; if the gate is missed, decide that day what to cut.
- Every PR states honestly which tests were skipped and what is not done (SPEC §10.8).
