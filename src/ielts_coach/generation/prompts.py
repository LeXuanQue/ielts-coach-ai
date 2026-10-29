"""Versioned prompt templates for question generation (docs/SPEC.md §9).

Never edit a released template in place: add ``QUESTION_GEN_V2`` and bump
``CURRENT_PROMPT_VERSION``, because cached questions are keyed by the version.
"""

CURRENT_PROMPT_VERSION = "QUESTION_GEN_V1"

QUESTION_GEN_V1 = """\
You write IELTS Academic Reading questions. Use ONLY the passage below.

PASSAGE (id {passage_id}):
\"\"\"
{passage_text}
\"\"\"

Write exactly {n} questions. Allowed types: {types}.

Return JSON only: a list of objects, no prose, no code fences. Each object has:
- "type": one of the allowed types
- "question_text": the question or statement
- "options": [] unless type is "matching_heading"; then a list like ["i. Heading", "ii. Heading"]
- "correct_answer":
    * true_false_notgiven -> "TRUE", "FALSE" or "NOT GIVEN"
    * matching_heading    -> the option label only, e.g. "ii"
    * fill_blank          -> the missing word(s); the question_text must contain "______" and
                             state the limit, e.g. "Write ONE WORD ONLY."
                             or "NO MORE THAN TWO WORDS."
- "accepted_variants": [] or other acceptable wordings of the answer
- "explanation": one or two sentences saying why the answer is correct
- "skill_tag": one of "detail", "main_idea", "inference", "vocabulary"
- "evidence": ONE sentence copied word for word from the passage that proves the answer.
    For a NOT GIVEN answer, "evidence" must be null.

Never invent facts that are not in the passage."""

RETRY_SUFFIX = """

Your previous answer was rejected:
{error}

Return the corrected JSON list only."""
