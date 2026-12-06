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


def show_rubric(feedback: dict[str, Any], label: str) -> None:
    st.metric(f"Estimated {label} band", feedback["overall_band"])
    st.caption("AI estimate for practice only — not an official IELTS score.")
    cols = st.columns(len(feedback["criteria"]))
    for col, (name, crit) in zip(cols, feedback["criteria"].items(), strict=True):
        col.metric(NAMES.get(name, name), crit["band"])
    for name, crit in feedback["criteria"].items():
        with st.expander(NAMES.get(name, name)):
            st.write(crit["comment"])
            for quote in crit.get("quotes", []):
                st.markdown(f"> {quote}")
    c1, c2 = st.columns(2)
    with c1:
        st.markdown("**Strengths**")
        for item in feedback.get("strengths", []):
            st.markdown(f"- {item}")
    with c2:
        st.markdown("**To improve**")
        for item in feedback.get("improvements", []):
            st.markdown(f"- {item}")
