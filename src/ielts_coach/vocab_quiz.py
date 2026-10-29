"""Build multiple-choice vocabulary quizzes and the matching answer keys.

Quiz items never contain the answer. Scoring later rebuilds the key from the stored
entry via ``vocab_question``, so it works with the same deterministic rules as Reading.
"""

import random
from collections.abc import Sequence

from pydantic import BaseModel

from ielts_coach.schemas import Question, VocabEntry

DISTRACTORS_PER_ITEM = 3


class QuizItem(BaseModel):
    """One multiple-choice item shown to the learner (no answer inside)."""

    question_id: str
    prompt: str
    options: list[str]
    topic: str
    band_level: str


def vocab_question_id(vocab_id: str) -> str:
    """``v_001`` -> ``v_001_qdef``; the ``_q`` keeps ``passage_id_of`` returning ``v_001``."""
    return f"{vocab_id}_qdef"


def vocab_question(entry: VocabEntry) -> Question:
    """The scoring key for ``entry``.

    Reuses the ``matching_heading`` rule (exact, case-insensitive match on the chosen
    option) so vocabulary needs no new question type in the data contract.
    """
    explanation = f"{entry.headword} ({entry.part_of_speech}): {entry.definition}"
    if entry.collocations:
        explanation += " Common collocations: " + ", ".join(entry.collocations) + "."
    explanation += f' Example: "{entry.example}"'
    return Question(
        question_id=vocab_question_id(entry.vocab_id),
        type="matching_heading",
        question_text=f"Which word or phrase means: {entry.definition}",
        options=(entry.headword,),
        correct_answer=entry.headword,
        explanation=explanation,
        skill_tag="vocabulary",
    )


def _pick_distractors(
    entry: VocabEntry, pool: Sequence[VocabEntry], rng: random.Random
) -> list[str]:
    """Up to three wrong headwords, preferring the same part of speech so they look plausible."""
    others = [e for e in pool if e.headword.lower() != entry.headword.lower()]
    same_pos = [e for e in others if e.part_of_speech == entry.part_of_speech]
    rest = [e for e in others if e.part_of_speech != entry.part_of_speech]
    rng.shuffle(same_pos)
    rng.shuffle(rest)
    return [e.headword for e in (same_pos + rest)[:DISTRACTORS_PER_ITEM]]


def build_quiz(
    candidates: Sequence[VocabEntry],
    pool: Sequence[VocabEntry],
    n: int,
    rng: random.Random,
) -> list[QuizItem]:
    """Pick up to ``n`` entries from ``candidates`` and build one item for each.

    ``pool`` is where distractors come from (normally every stored entry), so a narrow
    topic filter still gets four options.
    """
    chosen = rng.sample(list(candidates), k=min(n, len(candidates)))
    items: list[QuizItem] = []
    for entry in chosen:
        options = [entry.headword, *_pick_distractors(entry, pool, rng)]
        rng.shuffle(options)
        items.append(
            QuizItem(
                question_id=vocab_question_id(entry.vocab_id),
                prompt=vocab_question(entry).question_text,
                options=options,
                topic=entry.topic,
                band_level=entry.band_level,
            )
        )
    return items
