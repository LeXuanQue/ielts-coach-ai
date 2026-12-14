"""Writing Task 2: prompt, essay box with word count and timer, rubric feedback, history."""

import re
import time
from datetime import timedelta
from typing import Any

import api
import streamlit as st

from views.feedback import show_rubric
from views.ui import empty_state, page_header

_WORD = re.compile(r"[A-Za-z0-9]+(?:['’-][A-Za-z0-9]+)*")
MIN_ESSAY_WORDS = 30
MAX_ESSAY_WORDS = 1000


@st.fragment(run_every=timedelta(seconds=1))
def _timer(start_key: str, limit_minutes: int) -> None:
    """Live countdown; only this fragment reruns each second, not the essay box."""
    if start_key not in st.session_state:
        return
    elapsed = int(time.time() - st.session_state[start_key])
    left = limit_minutes * 60 - elapsed
    if left > 0:
        st.markdown(f":blue-badge[:material/timer: {left // 60}:{left % 60:02d} left]")
    else:
        st.markdown(":red-badge[:material/timer_off: Time is up]")
    st.caption(f"Time used: {elapsed // 60} min {elapsed % 60:02d} s")


def _prompt_card(prompt: dict[str, Any], prompt_id: str) -> None:
    with st.container(border=True):
        st.markdown(f":blue-badge[{prompt['topic']}] :gray-badge[`{prompt_id}`]")
        st.markdown(f"##### {prompt['prompt_text']}")
        st.caption(
            f"Write at least {prompt['min_words']} words. "
            f"Suggested time: {prompt['time_limit_minutes']} min."
        )
        start_key = f"w_start_{prompt_id}"
        if st.button("Start timer", icon=":material/timer:"):
            st.session_state[start_key] = time.time()
        _timer(start_key, prompt["time_limit_minutes"])


def _word_count(words: int, minimum: int) -> None:
    colour = "green" if words >= minimum else "orange"
    st.markdown(f"Words: :{colour}[**{words}**] / {minimum}")
    st.progress(min(words / minimum, 1.0) if minimum else 1.0)


def _submit(learner: int, prompt_id: str, essay: str, words: int) -> None:
    if words < MIN_ESSAY_WORDS:
        st.warning(
            f"Your essay has {words} words; write at least {MIN_ESSAY_WORDS} words "
            "before submitting."
        )
    elif words > MAX_ESSAY_WORDS:
        st.warning(f"Your essay has {words} words; at most {MAX_ESSAY_WORDS} words are allowed.")
    else:
        with st.spinner("The examiner model is reading your essay…"):
            try:
                st.session_state[f"w_fb_{prompt_id}"] = api.post(
                    "/writing/submit",
                    {"learner_id": learner, "prompt_id": prompt_id, "essay_text": essay},
                )
            except api.ApiError as exc:
                api.show_error(exc)


def _history(learner: int) -> None:
    with st.expander("My past essays", icon=":material/history:"):
        try:
            history = api.get(f"/learners/{learner}/writing")
        except api.ApiError as exc:
            api.show_error(exc)
            return
        if not history:
            st.caption("No essays yet.")
        for row in history:
            st.markdown(
                f"**{row['created_at'][:16].replace('T', ' ')}** · {row['prompt_id']} · "
                f"band {row['overall_band']} · {row['word_count']} words"
            )


def render() -> None:
    page_header(
        "Writing Task 2",
        "Read the prompt, write your essay, then get rubric feedback on the four criteria.",
        icon="edit_note",
    )
    learner = api.require_learner()
    try:
        prompts = api.get("/writing/prompts")
    except api.ApiError as exc:
        api.show_error(exc)
        return
    if not prompts:
        empty_state("No writing prompts loaded.")
        return

    by_id = {p["prompt_id"]: p for p in prompts}
    prompt_id = st.selectbox(
        "Prompt", list(by_id), format_func=lambda i: f"{i} · {by_id[i]['topic']}"
    )
    prompt = by_id[prompt_id]

    left, right = st.columns([2, 3], gap="large")
    with left:
        _prompt_card(prompt, prompt_id)
        _history(learner)
    with right:
        essay = st.text_area(
            "Your essay",
            height=380,
            key=f"essay_{prompt_id}",
            placeholder="Introduction, two or three body paragraphs, conclusion…",
        )
        words = len(_WORD.findall(essay))
        _word_count(words, prompt["min_words"])
        if st.button("Submit for feedback", type="primary", icon=":material/send:"):
            _submit(learner, prompt_id, essay, words)

    feedback = st.session_state.get(f"w_fb_{prompt_id}")
    if feedback:
        st.divider()
        if feedback["under_length"]:
            st.warning(f"Under length: {feedback['word_count']} words.")
        show_rubric(feedback, "Writing")
