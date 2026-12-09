"""Writing Task 2: prompt, essay box with word count and timer, rubric feedback, history."""

import re
import time

import api
import streamlit as st

from views.feedback import show_rubric

_WORD = re.compile(r"[A-Za-z0-9]+(?:['’-][A-Za-z0-9]+)*")
MIN_ESSAY_WORDS = 30
MAX_ESSAY_WORDS = 1000


def render() -> None:
    st.title("✍️ Writing Task 2")
    learner = api.require_learner()
    try:
        prompts = api.get("/writing/prompts")
    except api.ApiError as exc:
        api.show_error(exc)
        return
    if not prompts:
        st.info("No writing prompts loaded.")
        return

    by_id = {p["prompt_id"]: p for p in prompts}
    prompt_id = st.selectbox(
        "Prompt", list(by_id), format_func=lambda i: f"{i} · {by_id[i]['topic']}"
    )
    prompt = by_id[prompt_id]
    st.info(prompt["prompt_text"])
    st.caption(
        f"Write at least {prompt['min_words']} words. "
        f"Suggested time: {prompt['time_limit_minutes']} min."
    )

    start_key = f"w_start_{prompt_id}"
    if st.button("⏱️ Start timer"):
        st.session_state[start_key] = time.time()
    if start_key in st.session_state:
        elapsed = int(time.time() - st.session_state[start_key])
        left = prompt["time_limit_minutes"] * 60 - elapsed
        st.write(
            f"Time used: {elapsed // 60} min {elapsed % 60:02d} s"
            + ("" if left > 0 else " — **time is up**")
        )

    essay = st.text_area("Your essay", height=360, key=f"essay_{prompt_id}")
    words = len(_WORD.findall(essay))
    colour = "green" if words >= prompt["min_words"] else "orange"
    st.markdown(f"Words: :{colour}[**{words}**] / {prompt['min_words']}")

    if st.button("Submit for feedback", type="primary"):
        if words < MIN_ESSAY_WORDS:
            st.warning(
                f"Your essay has {words} words; write at least {MIN_ESSAY_WORDS} words "
                "before submitting."
            )
        elif words > MAX_ESSAY_WORDS:
            st.warning(
                f"Your essay has {words} words; at most {MAX_ESSAY_WORDS} words are allowed."
            )
        else:
            with st.spinner("The examiner model is reading your essay…"):
                try:
                    st.session_state[f"w_fb_{prompt_id}"] = api.post(
                        "/writing/submit",
                        {"learner_id": learner, "prompt_id": prompt_id, "essay_text": essay},
                    )
                except api.ApiError as exc:
                    api.show_error(exc)
    feedback = st.session_state.get(f"w_fb_{prompt_id}")
    if feedback:
        if feedback["under_length"]:
            st.warning(f"Under length: {feedback['word_count']} words.")
        show_rubric(feedback, "Writing")

    with st.expander("🗂️ My past essays"):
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
