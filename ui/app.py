"""IELTS Coach AI: Streamlit front end. Run with `uv run streamlit run ui/app.py`."""

import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent))

import api  # noqa: E402
from views import listening, progress, reading, speaking, vocab, writing  # noqa: E402

st.set_page_config(page_title="IELTS Coach AI", page_icon="📘", layout="wide")


def sidebar() -> None:
    st.sidebar.title("IELTS Coach AI")
    lid = api.learner_id()
    if lid is not None:
        st.sidebar.success(f"Learner #{lid}: {st.session_state.get('learner_name', '')}")
    with st.sidebar.expander("Learner profile", expanded=lid is None):
        with st.form("new_learner"):
            name = st.text_input("Name")
            band = st.slider("Target band", 4.0, 9.0, 6.5, 0.5)
            if st.form_submit_button("Create profile") and name.strip():
                try:
                    learner = api.post("/learners", {"name": name, "target_band": band})
                except api.ApiError as exc:
                    api.show_error(exc)
                else:
                    st.session_state.learner_id = learner["id"]
                    st.session_state.learner_name = learner["name"]
                    st.rerun()
        existing = st.number_input("…or use an existing learner id", min_value=1, step=1)
        if st.button("Use this id"):
            st.session_state.learner_id = int(existing)
            st.session_state.learner_name = ""
            st.rerun()
    st.sidebar.caption(
        "Reading, Listening and Vocab are scored by fixed rules. Writing and Speaking bands "
        "are AI **estimates**, not official IELTS scores."
    )


sidebar()
nav = st.navigation(
    [
        st.Page(reading.render, title="Reading", icon="📖", url_path="reading", default=True),
        st.Page(listening.render, title="Listening", icon="🎧", url_path="listening"),
        st.Page(writing.render, title="Writing", icon="✍️", url_path="writing"),
        st.Page(speaking.render, title="Speaking", icon="🎤", url_path="speaking"),
        st.Page(vocab.render, title="Vocabulary", icon="🔤", url_path="vocab"),
        st.Page(progress.render, title="Progress", icon="📈", url_path="progress"),
    ]
)
nav.run()
