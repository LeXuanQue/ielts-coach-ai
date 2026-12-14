"""Reading: pick a passage (or search for one), answer, get rule-based scores."""

from typing import Any

import api
import streamlit as st

from views.common import answer_input, score_all, show_results
from views.ui import empty_state, page_header

SEARCH_CHUNKS = 20  # the API maximum: enough chunks to reach several different passages
SEARCH_RESULTS = 5
PANE_HEIGHT = 620  # passage and questions scroll side by side, as in the computer-based test
SNIPPET_CHARS = 220


def _best_per_passage(hits: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Keep the first (best-scoring) chunk of each passage; hits arrive best first."""
    best: dict[str, dict[str, Any]] = {}
    for hit in hits:
        best.setdefault(hit["passage_id"], hit)
    return list(best.values())[:SEARCH_RESULTS]


def _open_passage(passage_id: str) -> None:
    """Button callback: runs before the page is redrawn, so the filters can still be reset."""
    st.session_state.r_passage = passage_id
    st.session_state.r_topic = "Any"
    st.session_state.r_difficulty = "Any"
    st.session_state.pop("r_hits", None)


def _show_hit(hit: dict[str, Any]) -> None:
    with st.container(border=True):
        text_col, button_col = st.columns([5, 1], vertical_alignment="center")
        with text_col:
            st.markdown(f"**{hit['title']}**")
            st.markdown(
                f":blue-badge[{hit['topic']}] :gray-badge[{hit['difficulty']}] "
                f":gray-badge[`{hit['passage_id']}`] :green-badge[match {hit['score']:.2f}]"
            )
            st.caption(hit["text"][:SNIPPET_CHARS] + "…")
        button_col.button(
            f"Open {hit['passage_id']}",
            key=f"open_{hit['passage_id']}",
            on_click=_open_passage,
            args=(hit["passage_id"],),
            width="stretch",
        )


def _search() -> None:
    with st.expander("Find passages by meaning (RAG search)", icon=":material/search:"):
        query = st.text_input(
            "What do you want to read about?",
            key="r_query",
            placeholder="e.g. how sleep helps memory",
        )
        if st.button("Search", type="primary") and query.strip():
            try:
                found = api.post("/passages/search", {"query": query, "k": SEARCH_CHUNKS})
            except api.ApiError as exc:
                st.session_state.pop("r_hits", None)
                api.show_error(exc)
                st.caption("Search needs `python -m ielts_coach.scripts.ingest` to have been run.")
                return
            # Kept in the session: clicking "Open" reruns the page with "Search" not pressed.
            st.session_state.r_hits = _best_per_passage(found)

        hits = st.session_state.get("r_hits")
        if hits is None:
            return
        if not hits:
            empty_state("No matches.")
        for hit in hits:
            _show_hit(hit)


def _show_text(text: str) -> None:
    """Letter the paragraphs: matching-heading questions refer to "Paragraph C"."""
    paragraphs = [p for p in text.split("\n\n") if p.strip()]
    for position, paragraph in enumerate(paragraphs):
        st.markdown(f"**{chr(ord('A') + position)}**  {paragraph}")


def _pick_passage() -> str | None:
    c1, c2, c3 = st.columns([1, 1, 2])
    topic = c1.selectbox("Topic", api.TOPICS, key="r_topic")
    difficulty = c2.selectbox("Difficulty", api.DIFFICULTIES, key="r_difficulty")
    try:
        passages = api.get("/passages", topic=topic, difficulty=difficulty)
    except api.ApiError as exc:
        api.show_error(exc)
        return None
    if not passages:
        empty_state("No passages match these filters.")
        return None

    ids = [p["passage_id"] for p in passages]
    labels = {
        p["passage_id"]: f"{p['title']} ({p['difficulty']}, {p['question_count']} q)"
        for p in passages
    }
    current = st.session_state.get("r_passage")
    index = ids.index(current) if current in ids else 0
    passage_id = c3.selectbox("Passage", ids, index=index, format_func=labels.get)
    st.session_state.r_passage = passage_id
    return passage_id


def _show_passage(passage: dict[str, Any]) -> None:
    with st.container(border=True, height=PANE_HEIGHT):
        st.header(passage["title"])
        st.markdown(
            f":blue-badge[{passage.get('topic', '')}] :gray-badge[{passage.get('difficulty', '')}]"
        )
        _show_text(passage["text"])
        st.caption(f"Source: {passage['source']} · Licence: {passage['license']}")
        if passage.get("attribution"):
            st.caption(passage["attribution"])


def _generate_questions(passage_id: str) -> None:
    if st.button("Generate 3 new questions with AI", icon=":material/auto_awesome:"):
        with st.spinner("Generating and checking questions…"):
            try:
                generated = api.post("/questions/generate", {"passage_id": passage_id, "n": 3})
                st.session_state[f"gen_{passage_id}"] = generated["questions"]
            except api.ApiError as exc:
                api.show_error(exc)


def _show_questions(passage_id: str, questions: list[dict[str, Any]]) -> None:
    _generate_questions(passage_id)
    generated = st.session_state.get(f"gen_{passage_id}", [])
    public = [
        {k: q[k] for k in ("question_id", "type", "question_text", "options")} for q in generated
    ]
    all_questions = questions + public
    if not all_questions:
        empty_state("This passage has no questions yet.")
        return

    with st.container(border=True, height=PANE_HEIGHT):
        st.markdown(f"**Questions 1–{len(all_questions)}**")
        with st.form(f"answers_{passage_id}", border=False):
            answers = {
                q["question_id"]: answer_input(q, f"a_{q['question_id']}") for q in all_questions
            }
            submitted = st.form_submit_button("Check answers", type="primary", width="stretch")
    if submitted:
        st.session_state[f"res_{passage_id}"] = score_all(all_questions, answers, "reading")
    results = st.session_state.get(f"res_{passage_id}")
    if results:
        show_results(all_questions, results)


def render() -> None:
    page_header(
        "Reading",
        "Pick a passage or search by meaning, answer the questions, then check your score.",
        icon="menu_book",
    )
    _search()
    passage_id = _pick_passage()
    if passage_id is None:
        return
    passage = api.get(f"/passages/{passage_id}")
    left, right = st.columns([3, 2], gap="large")
    with left:
        _show_passage(passage)
    with right:
        _show_questions(passage_id, passage["questions"])
