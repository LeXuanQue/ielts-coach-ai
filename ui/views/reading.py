"""Reading: pick a passage (or search for one), answer, get rule-based scores."""

import api
import streamlit as st

from views.common import answer_input, score_all, show_results


def _search() -> None:
    with st.expander("🔎 Find passages by meaning (RAG search)"):
        query = st.text_input("What do you want to read about?", key="r_query")
        if st.button("Search") and query.strip():
            try:
                hits = api.post("/passages/search", {"query": query, "k": 5})
            except api.ApiError as exc:
                api.show_error(exc)
                st.caption("Search needs `python -m ielts_coach.scripts.ingest` to have been run.")
                return
            if not hits:
                st.info("No matches.")
            for hit in hits:
                st.markdown(
                    f"**{hit['title']}** · `{hit['passage_id']}` · {hit['topic']} · "
                    f"{hit['difficulty']} · score {hit['score']:.2f}"
                )
                st.caption(hit["text"][:300] + "…")
                if st.button(
                    f"Open {hit['passage_id']}",
                    key=f"open_{hit['passage_id']}_{hit['chunk_index']}",
                ):
                    st.session_state.r_passage = hit["passage_id"]
                    st.rerun()


def render() -> None:
    st.title("📖 Reading")
    _search()

    c1, c2 = st.columns(2)
    topic = c1.selectbox("Topic", api.TOPICS)
    difficulty = c2.selectbox("Difficulty", api.DIFFICULTIES)
    try:
        passages = api.get("/passages", topic=topic, difficulty=difficulty)
    except api.ApiError as exc:
        api.show_error(exc)
        return
    if not passages:
        st.info("No passages match these filters.")
        return

    ids = [p["passage_id"] for p in passages]
    labels = {
        p["passage_id"]: f"{p['title']} ({p['difficulty']}, {p['question_count']} q)"
        for p in passages
    }
    current = st.session_state.get("r_passage")
    index = ids.index(current) if current in ids else 0
    passage_id = st.selectbox("Passage", ids, index=index, format_func=labels.get)
    st.session_state.r_passage = passage_id

    passage = api.get(f"/passages/{passage_id}")
    left, right = st.columns([3, 2], gap="large")
    with left:
        st.header(passage["title"])
        for paragraph in passage["text"].split("\n\n"):
            st.markdown(paragraph)
        st.caption(f"Source: {passage['source']} · Licence: {passage['license']}")
        if passage.get("attribution"):
            st.caption(passage["attribution"])

    with right:
        questions = passage["questions"]
        if st.button("✨ Generate 3 new questions with AI"):
            with st.spinner("Generating and checking questions…"):
                try:
                    generated = api.post("/questions/generate", {"passage_id": passage_id, "n": 3})
                    st.session_state[f"gen_{passage_id}"] = generated["questions"]
                except api.ApiError as exc:
                    api.show_error(exc)
        generated = st.session_state.get(f"gen_{passage_id}", [])
        public = [
            {k: q[k] for k in ("question_id", "type", "question_text", "options")}
            for q in generated
        ]
        all_questions = questions + public
        if not all_questions:
            st.info("This passage has no questions yet.")
            return

        with st.form(f"answers_{passage_id}"):
            answers = {
                q["question_id"]: answer_input(q, f"a_{q['question_id']}") for q in all_questions
            }
            submitted = st.form_submit_button("Check answers", type="primary")
        if submitted:
            st.session_state[f"res_{passage_id}"] = score_all(all_questions, answers, "reading")
        results = st.session_state.get(f"res_{passage_id}")
        if results:
            show_results(all_questions, results)
