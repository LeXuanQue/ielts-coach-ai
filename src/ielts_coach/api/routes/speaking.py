"""Speaking Part 1/2 (docs/SPEC.md §6.5, §6.7, §7, §14.4). Results are always estimates.

The audio is written to a temporary file for ASR and deleted straight after (§6.8).
"""

import tempfile
from datetime import datetime
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from ielts_coach.api.routes.writing import error_response, llm_upstream_response
from ielts_coach.config import Settings, get_settings
from ielts_coach.db.models import SpeakingAttemptRow
from ielts_coach.db.repository import Repository
from ielts_coach.db.session import get_repository
from ielts_coach.generation.prompts import SPEAKING_RUBRIC_VERSION
from ielts_coach.generation.question_gen import LLMUpstreamError
from ielts_coach.generation.rubric import AnthropicRubricLLM, RubricError, RubricLLM
from ielts_coach.schemas import SpeakingFeedback
from ielts_coach.speaking.asr import ASR, ASRError, ASRUnavailableError, get_whisper
from ielts_coach.speaking.grader import grade_transcript
from ielts_coach.speaking.metrics import compute_metrics

router = APIRouter(tags=["speaking"])

RepoDep = Annotated[Repository, Depends(get_repository)]

ALLOWED_AUDIO = frozenset({".wav", ".mp3", ".m4a", ".webm", ".ogg"})
MAX_AUDIO_BYTES = 10 * 1024 * 1024
DURATION_GRACE_SECONDS = 15


class SpeakingPromptOut(BaseModel):
    prompt_id: str
    part: int
    topic: str
    prompt_text: str
    cue_points: list[str]
    prep_seconds: int
    max_speak_seconds: int


class SpeakingAttemptOut(BaseModel):
    attempt_id: int
    prompt_id: str
    transcript: str
    overall_band: float
    created_at: datetime


def get_speaking_llm(settings: Annotated[Settings, Depends(get_settings)]) -> RubricLLM | None:
    """The real Anthropic client, or ``None`` if no key is set. Tests override with a fake."""
    if settings.anthropic_api_key is None:
        return None
    return AnthropicRubricLLM(settings.anthropic_api_key, settings.llm_model)


def get_asr(settings: Annotated[Settings, Depends(get_settings)]) -> ASR:
    """faster-whisper wrapper (model loads lazily on first transcription). Tests override."""
    return get_whisper(settings.asr_model)


@router.get("/speaking/prompts", response_model=list[SpeakingPromptOut])
def list_prompts(
    repo: RepoDep, part: int | None = None, topic: str | None = None
) -> list[SpeakingPromptOut]:
    return [
        SpeakingPromptOut(
            prompt_id=row.prompt_id,
            part=row.part,
            topic=row.topic,
            prompt_text=row.prompt_text,
            cue_points=list(row.cue_points),
            prep_seconds=row.prep_seconds,
            max_speak_seconds=row.max_speak_seconds,
        )
        for row in repo.list_speaking_prompts(part, topic)
    ]


@router.post(
    "/speaking/submit",
    response_model=SpeakingFeedback,
    responses={413: {}, 415: {}, 502: {}},
)
def submit(
    repo: RepoDep,
    llm: Annotated[RubricLLM | None, Depends(get_speaking_llm)],
    asr: Annotated[ASR, Depends(get_asr)],
    learner_id: Annotated[int, Form()],
    prompt_id: Annotated[str, Form()],
    audio: Annotated[UploadFile, File()],
) -> SpeakingFeedback | JSONResponse:
    """Transcribe, measure fluency, grade with SPEAKING_RUBRIC_V1 and store the attempt."""
    if repo.get_learner(learner_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Learner {learner_id} not found")
    prompt = repo.get_speaking_prompt(prompt_id)
    if prompt is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Speaking prompt {prompt_id!r} not found")

    suffix = Path(audio.filename or "").suffix.lower()
    if suffix not in ALLOWED_AUDIO:
        return error_response(
            415, "unsupported_audio_type", f"Use one of: {', '.join(sorted(ALLOWED_AUDIO))}"
        )
    data = audio.file.read(MAX_AUDIO_BYTES + 1)
    if len(data) > MAX_AUDIO_BYTES:
        return error_response(413, "audio_too_large", "The recording is larger than 10 MB.")
    if not data:
        return error_response(502, "asr_failed", "The recording is empty.")
    if llm is None:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "ANTHROPIC_API_KEY is not configured"
        )

    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / f"recording{suffix}"
        path.write_bytes(data)
        try:
            result = asr.transcribe(path)
        except ASRUnavailableError as exc:
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from exc
        except ASRError as exc:
            return error_response(502, "asr_failed", str(exc))

    limit = prompt.max_speak_seconds + DURATION_GRACE_SECONDS
    if result.duration_seconds > limit:
        return error_response(
            413, "audio_too_large", f"The recording is longer than {limit} seconds."
        )

    metrics = compute_metrics(result.words, result.duration_seconds)
    try:
        grade = grade_transcript(prompt.part, prompt.prompt_text, result.text, metrics, llm)
    except RubricError as exc:
        return error_response(
            502, "llm_invalid_output", f"The model returned invalid feedback twice: {exc}"
        )
    except LLMUpstreamError as exc:
        return llm_upstream_response(exc)

    row = repo.save_speaking_attempt(
        SpeakingAttemptRow(
            learner_id=learner_id,
            prompt_id=prompt.prompt_id,
            transcript=result.text,
            metrics=metrics.model_dump(mode="json"),
            criteria=grade.assessment.criteria.model_dump(mode="json"),
            overall_band=grade.overall_band,
            asr_model=asr.model_name,
            rubric_version=SPEAKING_RUBRIC_VERSION,
        )
    )
    return SpeakingFeedback(
        attempt_id=row.id,
        transcript=result.text,
        metrics=metrics,
        criteria=grade.assessment.criteria,
        overall_band=grade.overall_band,
        strengths=grade.assessment.strengths,
        improvements=grade.assessment.improvements,
        asr_model=asr.model_name,
        rubric_version=SPEAKING_RUBRIC_VERSION,
    )


@router.get("/learners/{learner_id}/speaking", response_model=list[SpeakingAttemptOut])
def history(learner_id: int, repo: RepoDep) -> list[SpeakingAttemptOut]:
    """The learner's past attempts, newest first."""
    if repo.get_learner(learner_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Learner {learner_id} not found")
    return [
        SpeakingAttemptOut(
            attempt_id=row.id,
            prompt_id=row.prompt_id,
            transcript=row.transcript,
            overall_band=row.overall_band,
            created_at=row.created_at,
        )
        for row in repo.speaking_history(learner_id)
    ]
