# Evaluation Data Guide (`data/eval/`)

Real human-banded essays and speech recordings stay out of git (`.gitignore` ignores `data/eval/writing_essays.json` and `data/eval/audio/`). Only `data/eval/retrieval_queries.json` and `data/eval/writing_essays.example.json` are tracked.

## What to prepare

1. **Writing essays (`data/eval/writing_essays.json`)**
   - Collect **at least 10 essays** (below 10, `eval_writing` prints a warning that the score is not meaningful).
   - Each essay must be banded by **a person who is not the essay author and not an LLM**. Keep a separate record (not committed to git) noting **who banded each essay** (and optionally encode the rater/item id in `essay_id`).
   - Do **not** run evaluation on `writing_essays.example.json` — it contains fake placeholder entries marked `"EXAMPLE-DO-NOT-USE"`.

2. **Speech recordings (`data/eval/audio/`)**
   - Record **at least 5 audio clips** (`.wav`, `.mp3`, `.m4a`, `.flac`, `.ogg`, or `.webm`).
   - Next to each `<name>.<ext>`, place an exact typed reference transcript `<name>.txt` written as **plainly spoken text** (matching what the speaker actually said).

3. **Retrieval queries (`data/eval/retrieval_queries.json`)**
   - Queries used for RAG evaluation must be written by **someone who has not read the passages** in `data/raw/passages/`, so wording does not unfairly leak passage phrasing.

## File formats

### `data/eval/writing_essays.json`
Either a JSON array of objects or `{"essays": [...]}` matching [writing_essays.example.json](writing_essays.example.json):

- `prompt_text` (non-empty string): the Task 2 prompt shown to the writer.
- `min_words` (integer `>= 1`): minimum word count for the prompt (typically `250`).
- `essay` (non-empty string): learner essay text.
- `human_band` (float `0`–`9` in `0.5` steps): human-assigned band score.
- `essay_id` (optional non-empty string): identifier printed in per-essay output.

Extra fields are rejected (`extra="forbid"`).

### `data/eval/audio/`
Each recording `<name>.<ext>` must have a UTF-8 companion `<name>.txt` in the same folder:

```text
data/eval/audio/
  clip_01.wav
  clip_01.txt
  clip_02.wav
  clip_02.txt
```

## Commands to run

Make sure `LLM_PROVIDER`, credentials (`ANTHROPIC_API_KEY` or `LLM_BASE_URL`/`LLM_API_KEY`), and `LLM_MODEL` are configured in `.env` before running the Writing commands, and that `faster-whisper` is installed before running `eval_asr`.

- **Writing accuracy, signed bias, and per-item/band-group audit:**
  ```powershell
  uv run python -m ielts_coach.scripts.eval_writing --essays data/eval/writing_essays.json --details
  ```
- **Writing grader stability across essays (5 runs each by default):**
  ```powershell
  uv run python -m ielts_coach.scripts.eval_stability --essays data/eval/writing_essays.json --all
  ```
- **Speaking accuracy, audit tables, and stability (`data/eval/speaking_samples.json`, see `speaking_samples.example.json`):**
  ```powershell
  uv run python -m ielts_coach.scripts.eval_speaking --samples data/eval/speaking_samples.json --details
  uv run python -m ielts_coach.scripts.eval_speaking --samples data/eval/speaking_samples.json --stability --all
  ```
- **ASR word error rate (WER):**
  ```powershell
  uv run python -m ielts_coach.scripts.eval_asr --audio-dir data/eval/audio
  ```
- **Retrieval vs BM25 keyword baseline:**
  ```powershell
  uv run python -m ielts_coach.scripts.eval_retrieval --compare
  ```

> **Model note:** Numbers measured with one LLM (`LLM_PROVIDER` + `LLM_MODEL`) **do not carry over to another model**. Re-run `eval_writing` and `eval_stability --all` whenever you switch providers or models, and record the exact model name alongside every reported table.
