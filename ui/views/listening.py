"""Listening: play the recording, answer, see the score and then the transcript."""

import api
import streamlit as st

from views.common import answer_input, score_all, show_results
from views.ui import empty_state, page_header


def render() -> None:
    page_header(
        "Listening",
        "Play the recording, answer while you listen, then check your score and the transcript.",
        icon="headphones",
    )
    c1, c2, c3 = st.columns([1, 1, 2])
    topic = c1.selectbox("Topic", api.TOPICS, key="l_topic")
    difficulty = c2.selectbox("Difficulty", api.DIFFICULTIES, key="l_diff")
    try:
        items = api.get("/listening/items", topic=topic, difficulty=difficulty)
    except api.ApiError as exc:
        api.show_error(exc)
        return
    if not items:
        empty_state("No listening items match these filters.")
        return

    labels = {
        i["listening_id"]: f"{i['title']} ({i['difficulty']}, {i['duration_seconds']:.0f}s)"
        for i in items
    }
    item_id = c3.selectbox("Recording", list(labels), format_func=labels.get)
    item = api.get(f"/listening/items/{item_id}")

    left, right = st.columns([2, 3], gap="large")
    with left, st.container(border=True):
        st.markdown(f"#### {item['title']}")
        try:
            audio = api.get(f"/listening/items/{item_id}/audio")
            st.audio(audio)
        except api.ApiError as exc:
            api.show_error(exc)
        st.markdown(":material/hearing: Listen, then answer. In the exam you hear it **once**.")
        st.caption(f"Source: {item['source']} · Licence: {item['license']}")

    with right:
        with st.form(f"l_answers_{item_id}"):
            answers = {
                q["question_id"]: answer_input(q, f"la_{q['question_id']}")
                for q in item["questions"]
            }
            submitted = st.form_submit_button("Check answers", type="primary", width="stretch")
        if submitted:
            st.session_state[f"lres_{item_id}"] = score_all(item["questions"], answers, "listening")

        results = st.session_state.get(f"lres_{item_id}")
        if results:
            show_results(item["questions"], results)
            try:
                transcript = api.get(
                    f"/listening/items/{item_id}/transcript", learner_id=api.require_learner()
                )
                with st.expander("Transcript", icon=":material/description:"):
                    st.write(transcript["transcript"])
            except api.ApiError as exc:
                api.show_error(exc)
