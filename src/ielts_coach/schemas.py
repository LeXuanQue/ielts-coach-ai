"""Pydantic models mirroring the data contracts in docs/SPEC.md §6.

All models are frozen (immutable) and reject unknown fields, so a typo in a JSON
file becomes a clear validation error instead of silently missing data.
"""

from typing import Annotated, Literal

from pydantic import (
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
QuestionType = Literal["true_false_notgiven", "matching_heading", "fill_blank"]
SkillTag = Literal["detail", "main_idea", "inference", "vocabulary"]

TFNG_ANSWERS = frozenset({"true", "false", "not given"})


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

        if self.type == "matching_heading":
            if not self.options:
                raise ValueError("matching_heading questions need options (the list of headings)")
            labels = [option_label(option) for option in self.options]
            if answer not in labels:
                raise ValueError(
                    f"correct_answer {self.correct_answer!r} is not one of the option labels: "
                    + ", ".join(labels)
                )

        return self


class Passage(_Frozen):
    """An IELTS-style reading passage plus its hand-written questions."""

    passage_id: NonEmptyStr
    title: NonEmptyStr
    topic: Topic
    difficulty: Difficulty
    source: NonEmptyStr  # origin / licence note is mandatory (see docs/SPEC.md §10 rule 7)
    text: NonEmptyStr
    questions: tuple[Question, ...] = ()

    @field_validator("questions")
    @classmethod
    def _check_questions_belong_to_passage(
        cls, questions: tuple[Question, ...], info: ValidationInfo
    ) -> tuple[Question, ...]:
        # passage_id / text are missing from info.data if they failed their own validation;
        # in that case we skip the checks that need them rather than report noise.
        passage_id = info.data.get("passage_id")
        text = info.data.get("text")
        problems: list[str] = []

        seen: set[str] = set()
        for question in questions:
            qid = question.question_id
            if passage_id is not None and not qid.startswith(f"{passage_id}_q"):
                problems.append(f"question_id {qid!r} must start with '{passage_id}_q'")
            if qid in seen:
                problems.append(f"duplicate question_id {qid!r}")
            seen.add(qid)

            has_evidence = text is not None and question.evidence is not None
            if has_evidence and not _evidence_in_text(question.evidence, text):
                problems.append(f"{qid}: evidence not found verbatim in passage text")

        if problems:
            raise ValueError("; ".join(problems))
        return questions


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
