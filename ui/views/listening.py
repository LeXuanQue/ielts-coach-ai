"""Listening: play the recording, answer, see the score and then the transcript."""

import api
import streamlit as st

from views.common import answer_input, score_all, show_results


def render() -> None:
    st.title("🎧 Listening")
    c1, c2 = st.columns(2)
    topic = c1.selectbox("Topic", api.TOPICS, key="l_topic")
    difficulty = c2.selectbox("Difficulty", api.DIFFICULTIES, key="l_diff")
    try:
        items = api.get("/listening/items", topic=topic, difficulty=difficulty)
    except api.ApiError as exc:
        api.show_error(exc)
        return
    if not items:
        st.info("No listening items match these filters.")
        return

    labels = {
        i["listening_id"]: f"{i['title']} ({i['difficulty']}, {i['duration_seconds']:.0f}s)"
        for i in items
    }
    item_id = st.selectbox("Recording", list(labels), format_func=labels.get)
    item = api.get(f"/listening/items/{item_id}")

    try:
        audio = api.get(f"/listening/items/{item_id}/audio")
        st.audio(audio)
    except api.ApiError as exc:
        api.show_error(exc)
    st.caption(f"Source: {item['source']} · Licence: {item['license']}")
    st.markdown("Listen to the recording, then answer. In the exam you hear it **once**.")

    with st.form(f"l_answers_{item_id}"):
        answers = {
            q["question_id"]: answer_input(q, f"la_{q['question_id']}") for q in item["questions"]
        }
        submitted = st.form_submit_button("Check answers", type="primary")
    if submitted:
        st.session_state[f"lres_{item_id}"] = score_all(item["questions"], answers, "listening")

    results = st.session_state.get(f"lres_{item_id}")
    if results:
        show_results(item["questions"], results)
        try:
            transcript = api.get(
                f"/listening/items/{item_id}/transcript", learner_id=api.require_learner()
            )
            with st.expander("📄 Transcript"):
                st.write(transcript["transcript"])
        except api.ApiError as exc:
            api.show_error(exc)
