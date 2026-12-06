"""Vocabulary quiz: multiple choice by topic and band."""

import api
import streamlit as st


def render() -> None:
    st.title("🔤 Vocabulary")
    c1, c2, c3 = st.columns(3)
    topic = c1.selectbox("Topic", api.TOPICS, key="v_topic")
    band = c2.selectbox("Band", api.DIFFICULTIES, key="v_band")
    n = c3.number_input("Questions", 1, 20, 5)
    if st.button("New quiz", type="primary"):
        body = {"n": int(n)}
        if topic != "Any":
            body["topic"] = topic
        if band != "Any":
            body["band_level"] = band
        try:
            st.session_state.v_items = api.post("/vocab/quiz", body)["items"]
            st.session_state.v_results = None
        except api.ApiError as exc:
            api.show_error(exc)

    items = st.session_state.get("v_items")
    if not items:
        st.caption("Pick a topic and band, then start a quiz.")
        return
    with st.form("vocab_quiz"):
        answers = {
            item["question_id"]: st.radio(
                item["prompt"], item["options"], index=None, key=f"v_{item['question_id']}"
            )
            for item in items
        }
        submitted = st.form_submit_button("Check")
    if submitted:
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
    results = st.session_state.get("v_results")
    if results:
        st.subheader(f"Score: {sum(r['is_correct'] for r in results.values())} / {len(items)}")
        for item in items:
            r = results.get(item["question_id"])
            if r:
                icon = "✅" if r["is_correct"] else "❌"
                st.markdown(f"{icon} **{r['correct_answer']}** — {r['explanation']}")
