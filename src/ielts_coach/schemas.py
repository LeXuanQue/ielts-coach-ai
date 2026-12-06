"""Pydantic models mirroring the data contracts in docs/SPEC.md §6.

All models are frozen (immutable) and reject unknown fields, so a typo in a JSON
file becomes a clear validation error instead of silently missing data.
"""

from datetime import date
from typing import Annotated, Literal, get_args

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    ValidationInfo,
    field_validator,
    model_validator,
)

NonEmptyStr = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]

Topic = Literal["environment", "technology", "health", "education", "society", "science", "history"]
Difficulty = Literal["band_5_6", "band_6_7", "band_7_8"]
QuestionType = Literal["true_false_notgiven", "matching_heading", "fill_blank", "multiple_choice"]
SkillTag = Literal["detail", "main_idea", "inference", "vocabulary"]

TFNG_ANSWERS = frozenset({"true", "false", "not given"})
LABELLED_TYPES = frozenset({"matching_heading", "multiple_choice"})  # answer = option label

# Licence allow-list (docs/SPEC.md §6.1, docs/DATA_SOURCES.md). NC / ND licences are never
# allowed. Adding a value here needs the leader's approval.
License = Literal["original", "public-domain", "CC0-1.0", "CC-BY-4.0", "CC-BY-2.5", "CC-BY-SA-4.0"]
ALLOWED_LICENSES: frozenset[str] = frozenset(get_args(License))
ATTRIBUTION_LICENSES: frozenset[str] = frozenset({"CC-BY-4.0", "CC-BY-2.5", "CC-BY-SA-4.0"})


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


def normalize_whitespace(text: str) -> str:
    """Collapse every run of whitespace (spaces, newlines, tabs) into one space."""
    return " ".join(text.split())


def _evidence_in_text(evidence: str | None, text: str | None) -> bool:
    """True if ``evidence`` appears in ``text``, ignoring line breaks and repeated spaces."""
    if evidence is None or text is None:
        return False
    return normalize_whitespace(evidence) in normalize_whitespace(text)


def option_label(option: str) -> str:
    """Return the label of a heading option, e.g. ``"ii. Absorbing rain"`` -> ``"ii"``."""
    return option.split(".", 1)[0].strip().lower()


class Question(_Frozen):
    """One IELTS Reading question with its answer key.

    ``evidence`` is the sentence quoted from the passage that proves the answer.
    It is optional for hand-written questions but required for LLM-generated ones
    (Phase 4), and must be ``None`` when the answer is NOT GIVEN.
    """

    question_id: NonEmptyStr
    type: QuestionType
    question_text: NonEmptyStr
    options: tuple[str, ...] = ()
    correct_answer: NonEmptyStr
    accepted_variants: tuple[str, ...] = ()
    explanation: NonEmptyStr
    skill_tag: SkillTag
    evidence: NonEmptyStr | None = None

    @model_validator(mode="after")
    def _check_answer_matches_type(self) -> "Question":
        answer = self.correct_answer.lower()

        if self.type == "true_false_notgiven":
            if answer not in TFNG_ANSWERS:
                raise ValueError(
                    "true_false_notgiven answer must be TRUE, FALSE or NOT GIVEN, "
                    f"got {self.correct_answer!r}"
                )
            if answer == "not given" and self.evidence is not None:
                raise ValueError("evidence must be null when the answer is NOT GIVEN")

        if self.type in LABELLED_TYPES:
            if not self.options:
                raise ValueError(f"{self.type} questions need options (labelled 'i. ...'/'A. ...')")
            labels = [option_label(option) for option in self.options]
            if answer not in labels:
                raise ValueError(
                    f"correct_answer {self.correct_answer!r} is not one of the option labels: "
                    + ", ".join(labels)
                )

        return self


class _Licensed(_Frozen):
    """Origin and licence fields shared by every content file (docs/SPEC.md §6.1).

    Anything not written by the team needs a URL and retrieval date; CC-BY / CC-BY-SA
    content also needs an attribution line.
    """

    source: NonEmptyStr  # origin note is mandatory (see docs/SPEC.md §10 rule 7)
    license: License
    source_url: NonEmptyStr | None = None
    retrieved_at: date | None = None
    attribution: NonEmptyStr | None = None

    @model_validator(mode="after")
    def _check_licence_fields(self) -> "_Licensed":
        problems: list[str] = []
        if self.license != "original":
            if self.source_url is None:
                problems.append(f"source_url is required for license {self.license!r}")
            if self.retrieved_at is None:
                problems.append(f"retrieved_at is required for license {self.license!r}")
        if self.license in ATTRIBUTION_LICENSES and self.attribution is None:
            problems.append(f"attribution is required for license {self.license!r}")
        if problems:
            raise ValueError("; ".join(problems))
        return self


def _question_problems(
    questions: tuple[Question, ...], owner_id: str | None, text: str | None
) -> list[str]:
    """Checks shared by passages and listening items: id prefix, duplicates, evidence.

    ``owner_id`` / ``text`` are ``None`` when they failed their own validation; the checks
    that need them are then skipped rather than reporting noise.
    """
    problems: list[str] = []
    seen: set[str] = set()
    for question in questions:
        qid = question.question_id
        if owner_id is not None and not qid.startswith(f"{owner_id}_q"):
            problems.append(f"question_id {qid!r} must start with '{owner_id}_q'")
        if qid in seen:
            problems.append(f"duplicate question_id {qid!r}")
        seen.add(qid)

        has_evidence = text is not None and question.evidence is not None
        if has_evidence and not _evidence_in_text(question.evidence, text):
            problems.append(f"{qid}: evidence not found verbatim in the source text")
    return problems


class Passage(_Licensed):
    """An IELTS-style reading passage plus its hand-written questions."""

    passage_id: NonEmptyStr
    title: NonEmptyStr
    topic: Topic
    difficulty: Difficulty
    text: NonEmptyStr
    questions: tuple[Question, ...] = ()

    @field_validator("questions")
    @classmethod
    def _check_questions_belong_to_passage(
        cls, questions: tuple[Question, ...], info: ValidationInfo
    ) -> tuple[Question, ...]:
        problems = _question_problems(questions, info.data.get("passage_id"), info.data.get("text"))
        if problems:
            raise ValueError("; ".join(problems))
        return questions


LISTENING_TYPES = frozenset({"fill_blank", "multiple_choice"})
AUDIO_FILE_PATTERN = r"^[A-Za-z0-9_-]+\.[A-Za-z0-9]+$"  # a bare name like l_001.mp3, no path


class ListeningItem(_Licensed):
    """A recording with its transcript and questions (docs/SPEC.md §6.3).

    The transcript contains the answers, so routes must never send it before the learner
    has submitted. Every question needs evidence quoted verbatim from the transcript.
    """

    listening_id: NonEmptyStr
    title: NonEmptyStr
    topic: Topic
    difficulty: Difficulty
    audio_file: Annotated[str, StringConstraints(pattern=AUDIO_FILE_PATTERN)]
    audio_sha256: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
    duration_seconds: float = Field(gt=0)
    transcript: NonEmptyStr
    questions: tuple[Question, ...] = ()

    @field_validator("questions")
    @classmethod
    def _check_listening_questions(
        cls, questions: tuple[Question, ...], info: ValidationInfo
    ) -> tuple[Question, ...]:
        problems = _question_problems(
            questions, info.data.get("listening_id"), info.data.get("transcript")
        )
        for question in questions:
            if question.type not in LISTENING_TYPES:
                problems.append(
                    f"{question.question_id}: listening questions must be "
                    f"fill_blank or multiple_choice, got {question.type!r}"
                )
            if question.evidence is None:
                problems.append(f"{question.question_id} needs evidence from the transcript")
        if problems:
            raise ValueError("; ".join(problems))
        return questions


class WritingPrompt(_Frozen):
    """A team-written Writing Task 2 prompt (docs/SPEC.md §6.4). ``task_1`` is not in v2."""

    prompt_id: NonEmptyStr
    task: Literal["task_2"]
    topic: Topic
    prompt_text: NonEmptyStr
    min_words: int = Field(ge=1)
    time_limit_minutes: int = Field(ge=1)
    source: NonEmptyStr
    license: Literal["original"]


class SpeakingPrompt(_Frozen):
    """A team-written Speaking Part 1 or 2 prompt (docs/SPEC.md §6.5). Part 3 is a stretch goal."""

    prompt_id: NonEmptyStr
    part: Literal[1, 2]
    topic: NonEmptyStr  # everyday topics such as "hometown" are allowed here
    prompt_text: NonEmptyStr
    cue_points: tuple[NonEmptyStr, ...] = ()
    prep_seconds: int = Field(ge=0)
    max_speak_seconds: int = Field(gt=0)
    source: NonEmptyStr
    license: Literal["original"]

    @model_validator(mode="after")
    def _check_cue_points(self) -> "SpeakingPrompt":
        if self.part == 2 and not self.cue_points:
            raise ValueError("Part 2 prompts need cue_points")
        if self.part == 1 and self.cue_points:
            raise ValueError("cue_points are only used in Part 2")
        return self


def make_chunk_id(passage_id: str, chunk_index: int) -> str:
    """Stable id used as the ChromaDB document id, e.g. ``p_001__c003``."""
    return f"{passage_id}__c{chunk_index:03d}"


class Chunk(_Frozen):
    """A retrieval-sized piece of a passage (produced by ``rag.chunking.chunk_passage``)."""

    passage_id: NonEmptyStr
    chunk_index: int = Field(ge=0)
    text: NonEmptyStr
    word_count: int = Field(ge=1)

    @property
    def chunk_id(self) -> str:
        return make_chunk_id(self.passage_id, self.chunk_index)

    @model_validator(mode="after")
    def _check_word_count(self) -> "Chunk":
        actual = len(self.text.split())
        if self.word_count != actual:
            raise ValueError(f"word_count={self.word_count} but text has {actual} words")
        return self


class RetrievedChunk(_Frozen):
    """A chunk returned by a search, with its similarity score and passage metadata.

    ``score`` is cosine similarity (1.0 = same direction, 0.0 = unrelated).
    """

    passage_id: NonEmptyStr
    chunk_index: int = Field(ge=0)
    text: NonEmptyStr
    score: float
    topic: Topic
    difficulty: Difficulty
    title: NonEmptyStr

    @property
    def chunk_id(self) -> str:
        return make_chunk_id(self.passage_id, self.chunk_index)


class VocabEntry(_Frozen):
    """One vocabulary item for the vocab quiz."""

    vocab_id: NonEmptyStr
    headword: NonEmptyStr
    part_of_speech: NonEmptyStr
    definition: NonEmptyStr
    collocations: tuple[str, ...] = ()
    example: NonEmptyStr
    topic: NonEmptyStr
    band_level: Difficulty


# --- Writing / Speaking feedback (docs/SPEC.md §6.6, §6.7, §14) ---------------------------


def _check_band(band: float) -> float:
    if not 0 <= band <= 9 or band * 2 != int(band * 2):
        raise ValueError(f"band must be between 0 and 9 in steps of 0.5, got {band}")
    return band


Band = Annotated[float, AfterValidator(_check_band)]
Ratio = Annotated[float, Field(ge=0, le=1)]
FeedbackList = Annotated[tuple[NonEmptyStr, ...], Field(min_length=1, max_length=3)]


class CriterionFeedback(_Frozen):
    """One rubric criterion. ``quotes`` must be verbatim from the essay/transcript (§14.1)."""

    band: Band
    comment: NonEmptyStr
    quotes: tuple[NonEmptyStr, ...] = ()


class WritingCriteria(_Frozen):
    task_response: CriterionFeedback
    coherence_cohesion: CriterionFeedback
    lexical_resource: CriterionFeedback
    grammatical_range_accuracy: CriterionFeedback


class WritingFeedback(_Frozen):
    """Writing Task 2 feedback (§6.6); always an estimate, never an official IELTS score.

    ``word_count``, ``under_length`` and ``overall_band`` are computed in code, not by the LLM.
    """

    submission_id: int
    word_count: int = Field(ge=0)
    under_length: bool
    criteria: WritingCriteria
    overall_band: Band
    strengths: FeedbackList
    improvements: FeedbackList
    is_estimate: Literal[True] = True
    rubric_version: NonEmptyStr
    model: NonEmptyStr


class SpeakingMetrics(_Frozen):
    """Fluency metrics computed in code from the ASR word timestamps (§14.4)."""

    duration_seconds: float = Field(ge=0)
    word_count: int = Field(ge=0)
    words_per_minute: float = Field(ge=0)
    pause_count: int = Field(ge=0)
    longest_pause_seconds: float = Field(ge=0)
    filler_count: int = Field(ge=0)
    filler_ratio: Ratio
    type_token_ratio: Ratio


class SpeakingCriteria(_Frozen):
    fluency_coherence: CriterionFeedback
    lexical_resource: CriterionFeedback
    grammatical_range_accuracy: CriterionFeedback


class SpeakingFeedback(_Frozen):
    """Speaking feedback (§6.7). Pronunciation is not scored in v2, so the overall band
    averages three criteria only (``is_partial``) and is always an estimate."""

    attempt_id: int
    transcript: NonEmptyStr
    metrics: SpeakingMetrics
    criteria: SpeakingCriteria
    pronunciation: None = None
    overall_band: Band
    strengths: tuple[NonEmptyStr, ...] = ()
    improvements: tuple[NonEmptyStr, ...] = ()
    is_estimate: Literal[True] = True
    is_partial: Literal[True] = True
    asr_model: NonEmptyStr
    rubric_version: NonEmptyStr
