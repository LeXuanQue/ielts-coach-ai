"""Presentation helpers shared by every page: header, score summary, empty states."""

import streamlit as st

GOOD_SCORE = 0.7  # at or above: green; below half: red; between: orange
PASS_SCORE = 0.5


def page_header(title: str, subtitle: str, icon: str) -> None:
    """Page title with a Material icon and a one-line description of what to do here."""
    st.title(f":material/{icon}: {title}")
    st.caption(subtitle)


def score_summary(correct: int, total: int) -> None:
    """Score line, a coloured percentage badge and a progress bar."""
    ratio = correct / total if total else 0.0
    colour = "green" if ratio >= GOOD_SCORE else "orange" if ratio >= PASS_SCORE else "red"
    with st.container(border=True):
        st.subheader(f"Score: {correct} / {total}")
        st.markdown(f":{colour}-badge[{round(ratio * 100)}% correct]")
        st.progress(ratio)


def empty_state(message: str) -> None:
    st.info(message, icon=":material/info:")
