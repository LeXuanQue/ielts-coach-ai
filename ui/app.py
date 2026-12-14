"""IELTS Coach AI: Streamlit front end. Run with `uv run streamlit run ui/app.py`."""

import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent))

import api  # noqa: E402
from views import listening, progress, reading, speaking, vocab, writing  # noqa: E402

st.set_page_config(
    page_title="IELTS Coach AI",
    page_icon=":material/school:",
    layout="wide",
    initial_sidebar_state="expanded",
)
ASSETS = Path(__file__).resolve().parent / "assets"
# Full wordmark on the dark sidebar; only the mark when the sidebar is collapsed (light page).
st.logo(str(ASSETS / "logo.svg"), size="large", icon_image=str(ASSETS / "logo_mark.svg"))


def _create_profile() -> None:
    with st.form("new_learner", border=False):
        name = st.text_input("Name", placeholder="e.g. Minh")
        band = st.slider("Target band", 4.0, 9.0, 6.5, 0.5)
        if st.form_submit_button("Create profile", type="primary", width="stretch"):
            if not name.strip():
                st.warning("Enter a name first.")
                return
            try:
                learner = api.post("/learners", {"name": name, "target_band": band})
            except api.ApiError as exc:
                api.show_error(exc)
            else:
                st.session_state.learner_id = learner["id"]
                st.session_state.learner_name = learner["name"]
                st.rerun()


def _use_existing() -> None:
    existing = st.number_input("Learner id", min_value=1, step=1)
    if st.button("Use this id", width="stretch"):
        st.session_state.learner_id = int(existing)
        st.session_state.learner_name = ""
        st.rerun()


def sidebar() -> None:
    with st.sidebar:
        st.caption("Practise the four skills and vocabulary, with instant feedback.")
        lid = api.learner_id()
        if lid is not None:
            name = st.session_state.get("learner_name", "")
            label = f"Learner #{lid}: {name}" if name else f"Learner #{lid}"
            st.success(label, icon=":material/person:")
        else:
            st.warning("No learner selected yet.", icon=":material/person_off:")
        with st.expander("Learner profile", expanded=lid is None, icon=":material/badge:"):
            new_tab, existing_tab = st.tabs(["New", "Existing"])
            with new_tab:
                _create_profile()
            with existing_tab:
                _use_existing()
        st.caption(
            "Reading, Listening and Vocab are scored by fixed rules. Writing and Speaking bands "
            "are AI **estimates**, not official IELTS scores."
        )


sidebar()
nav = st.navigation(
    {
        "Receptive skills": [
            st.Page(
                reading.render,
                title="Reading",
                icon=":material/menu_book:",
                url_path="reading",
                default=True,
            ),
            st.Page(
                listening.render,
                title="Listening",
                icon=":material/headphones:",
                url_path="listening",
            ),
            st.Page(
                vocab.render, title="Vocabulary", icon=":material/translate:", url_path="vocab"
            ),
        ],
        "Productive skills": [
            st.Page(
                writing.render, title="Writing", icon=":material/edit_note:", url_path="writing"
            ),
            st.Page(speaking.render, title="Speaking", icon=":material/mic:", url_path="speaking"),
        ],
        "Track": [
            st.Page(
                progress.render, title="Progress", icon=":material/insights:", url_path="progress"
            ),
        ],
    }
)
nav.run()
