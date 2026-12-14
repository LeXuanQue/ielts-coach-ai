"""Vocabulary quiz: multiple choice by topic and band."""

from typing import Any

import api
import streamlit as st

from views.ui import empty_state, page_header, score_summary


def _start_quiz(topic: str, band: str, n: int) -> None:
    body: dict[str, Any] = {"n": n}
    if topic != "Any":
        body["topic"] = topic
    if band != "Any":
        body["band_level"] = band
    try:
        st.session_state.v_items = api.post("/vocab/quiz", body)["items"]
        st.session_state.v_results = None
    except api.ApiError as exc:
        api.show_error(exc)


def _check(answers: dict[str, str | None]) -> None:
    learner = api.require_learner()
    results = {}
    for qid, answer in answers.items():
        try:
            results[qid] = api.post(
                "/score",
                {
                    "learner_id": learner,
                    "question_id": qid,
                    "user_answer": answer or "",
                    "module": "vocab",
                },
            )
        except api.ApiError as exc:
            api.show_error(exc)
    st.session_state.v_results = results


def _show_results(items: list[dict[str, Any]], results: dict[str, dict[str, Any]]) -> None:
    score_summary(sum(r["is_correct"] for r in results.values()), len(items))
    for item in items:
        r = results.get(item["question_id"])
        if not r:
            continue
        icon = ":material/check_circle:" if r["is_correct"] else ":material/cancel:"
        colour = "green" if r["is_correct"] else "red"
        st.markdown(f":{colour}[{icon}] **{r['correct_answer']}** — {r['explanation']}")


def render() -> None:
    page_header(
        "Vocabulary",
        "Choose a topic and band, then pick the word that fits each sentence.",
        icon="translate",
    )
    with st.container(border=True):
        c1, c2, c3, c4 = st.columns([2, 2, 1, 1], vertical_alignment="bottom")
        topic = c1.selectbox("Topic", api.TOPICS, key="v_topic")
        band = c2.selectbox("Band", api.DIFFICULTIES, key="v_band")
        n = c3.number_input("Questions", 1, 20, 5)
        if c4.button("New quiz", type="primary", width="stretch"):
            _start_quiz(topic, band, int(n))

    items = st.session_state.get("v_items")
    if not items:
        empty_state("Pick a topic and band, then start a quiz.")
        return
    with st.form("vocab_quiz"):
        answers = {
            item["question_id"]: st.radio(
                f"**{i}.** {item['prompt']}",
                item["options"],
                index=None,
                key=f"v_{item['question_id']}",
            )
            for i, item in enumerate(items, 1)
        }
        submitted = st.form_submit_button("Check", type="primary")
    if submitted:
        _check(answers)
    results = st.session_state.get("v_results")
    if results:
        _show_results(items, results)
