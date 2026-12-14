"""Widgets shared by Reading and Listening: answer inputs and scored results."""

from typing import Any

import api
import streamlit as st

from views.ui import score_summary


def answer_input(question: dict[str, Any], key: str) -> str:
    """The right widget for the question type; returns the answer to send to /score."""
    qtype = question["type"]
    if qtype == "true_false_notgiven":
        choice = st.radio(
            question["question_text"], ["TRUE", "FALSE", "NOT GIVEN"], index=None, key=key
        )
        return choice or ""
    if question.get("options"):
        choice = st.radio(question["question_text"], question["options"], index=None, key=key)
        return "" if choice is None else choice.split(".", 1)[0].strip()
    return st.text_input(question["question_text"], key=key)


def score_all(
    questions: list[dict[str, Any]], answers: dict[str, str], module: str
) -> dict[str, dict[str, Any]]:
    learner = api.require_learner()
    results: dict[str, dict[str, Any]] = {}
    for question in questions:
        qid = question["question_id"]
        try:
            results[qid] = api.post(
                "/score",
                {
                    "learner_id": learner,
                    "question_id": qid,
                    "user_answer": answers.get(qid, ""),
                    "module": module,
                },
            )
        except api.ApiError as exc:
            api.show_error(exc)
    return results


def show_results(questions: list[dict[str, Any]], results: dict[str, dict[str, Any]]) -> None:
    correct = sum(1 for r in results.values() if r["is_correct"])
    score_summary(correct, len(questions))
    for n, question in enumerate(questions, 1):
        result = results.get(question["question_id"])
        if result is None:
            continue
        ok = result["is_correct"]
        with st.expander(
            f"Q{n}. {question['question_text']}",
            expanded=not ok,
            icon=":material/check_circle:" if ok else ":material/cancel:",
        ):
            st.markdown(f"**Correct answer:** :green[{result['correct_answer']}]")
            st.markdown(result["explanation"])
            if result.get("error_type") and result["error_type"] != "wrong_answer":
                st.caption(f"Error type: {result['error_type'].replace('_', ' ')}")
