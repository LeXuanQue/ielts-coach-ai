# Demo run sheet (presentation: Mon 21 Dec 2026, Lab A1.604)

The presentation is 15 minutes in total. The timings below are a proposal that keeps the live demo
to about 7 minutes; agree the split before the first rehearsal (19-20 Dec).

## The day before

- [ ] On the demo laptop: `git switch main`, `git pull`, `uv sync --all-extras`.
- [ ] Set the LLM backend in `.env` (never show this file on the projector):
  - Option 1 (default): `LLM_PROVIDER=anthropic`, `ANTHROPIC_API_KEY=<key>`, `LLM_MODEL=claude-sonnet-5`
  - Option 2 (OpenAI-compatible API, e.g. Gemini, Groq, DeepSeek, or local Ollama): `LLM_PROVIDER=openai`, `LLM_BASE_URL=<url>`, `LLM_API_KEY=<key>` (optional for local servers), `LLM_MODEL=<model-id>`
- [ ] `uv run python -m ielts_coach.scripts.validate_data`
- [ ] `uv run python -m ielts_coach.scripts.ingest`
- [ ] `uv run python -m ielts_coach.scripts.ingest_vocab`
- [ ] Run `uv run python -m ielts_coach.scripts.preflight` first to verify data, Chroma collections, Listening audio files, LLM settings, and cached models before opening the UI.
- [ ] Record one Speaking answer, so the Whisper model (about 140 MB) is already downloaded.
- [ ] Record a backup video of the whole run below.
- [ ] Check that Reading, Listening, Vocabulary and Progress work with the network off (set
      `$env:HF_HUB_OFFLINE='1'` in the API terminal). Writing and Speaking feedback need the network.

## Ten minutes before

1. Terminal 1: `uv run uvicorn ielts_coach.api.main:app`
2. Terminal 2: `uv run streamlit run ui/app.py`
3. Open <http://localhost:8501> and create a learner profile.
4. **Run one passage search.** The first one loads the embedding model and took about 34 s on the
   development machine; later ones are instant.
5. Grade one short essay, so a wrong key or model name shows up now and not in front of the marker.

## Live run (about 7 minutes)

| Min | Screen | Do | Say |
|---|---|---|---|
| 1.5 | Reading | search by meaning, open a result, answer two questions, show the score and explanation | retrieval finds passages; rules score the answers, not the LLM |
| 1.0 | Vocabulary | answer a short quiz | same rule-based scoring |
| 1.0 | Listening | play part of a recording, answer, reveal the transcript | the transcript is hidden until you submit |
| 1.5 | Writing | paste a prepared essay and submit | four criteria; overall band computed in code; an **estimate** |
| 1.5 | Speaking | record about 20 s and submit | transcript, fluency metrics, three criteria; no pronunciation score |
| 0.5 | Progress | show accuracy by module and skill | closes the loop |

Prepare in advance: the search phrase, an essay of at least 250 words for one Writing prompt, and a
short spoken answer, also saved as a file. Use the same ones in every rehearsal.

## If something fails

| Problem | Do this |
|---|---|
| Writing or Speaking returns 502 or 503 | say that the model service failed, show the backup video, carry on |
| Microphone blocked by the browser | allow it for `localhost`; otherwise upload the prepared recording on the Speaking page |
| Search is slow | it is loading the model; talk about chunking and embeddings meanwhile |
| No network | skip Writing and Speaking and show the video for them |

## Likely questions

- Why not let the LLM score Reading? There is an answer key, so rules are exact and repeatable.
- How accurate are the Writing bands? Not validated against examiners. Say so.
- How good is retrieval? Quote only numbers from the final query set (`docs/REPORT.md` section 4.4).
- Where did the content come from? Answer exactly as the report states it.
