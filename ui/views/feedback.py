"""Rubric feedback display shared by Writing and Speaking."""

from typing import Any

import streamlit as st

NAMES = {
    "task_response": "Task Response",
    "coherence_cohesion": "Coherence & Cohesion",
    "lexical_resource": "Lexical Resource",
    "grammatical_range_accuracy": "Grammatical Range & Accuracy",
    "fluency_coherence": "Fluency & Coherence",
}
MAX_BAND = 9.0


def _criterion(name: str, crit: dict[str, Any]) -> None:
    with st.container(border=True):
        st.metric(NAMES.get(name, name), crit["band"])
        st.progress(min(crit["band"] / MAX_BAND, 1.0))
        with st.popover("Why this band", icon=":material/help:", width="stretch"):
            st.write(crit["comment"])
            for quote in crit.get("quotes", []):
                st.markdown(f"> {quote}")


def show_rubric(feedback: dict[str, Any], label: str) -> None:
    with st.container(border=True):
        st.metric(f"Estimated {label} band", feedback["overall_band"])
        st.progress(min(feedback["overall_band"] / MAX_BAND, 1.0))
        st.caption("AI estimate for practice only — not an official IELTS score.")

    cols = st.columns(len(feedback["criteria"]))
    for col, (name, crit) in zip(cols, feedback["criteria"].items(), strict=True):
        with col:
            _criterion(name, crit)

    c1, c2 = st.columns(2)
    with c1, st.container(border=True):
        st.markdown("**:green[:material/thumb_up:] Strengths**")
        for item in feedback.get("strengths", []):
            st.markdown(f"- {item}")
    with c2, st.container(border=True):
        st.markdown("**:orange[:material/trending_up:] To improve**")
        for item in feedback.get("improvements", []):
            st.markdown(f"- {item}")
