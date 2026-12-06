"""Progress: accuracy per module / skill / question type, and Writing/Speaking band trends."""

import api
import pandas as pd
import streamlit as st


def _table(buckets: dict[str, dict[str, float]], label: str) -> None:
    if not buckets:
        return
    frame = pd.DataFrame(
        [
            {
                label: k,
                "attempts": v["attempts"],
                "correct": v["correct"],
                "accuracy %": round(v["accuracy"] * 100),
            }
            for k, v in buckets.items()
        ]
    ).set_index(label)
    st.bar_chart(frame["accuracy %"])
    st.dataframe(frame, width="stretch")


def render() -> None:
    st.title("📈 Progress")
    learner = api.require_learner()
    try:
        data = api.get(f"/learners/{learner}/progress")
    except api.ApiError as exc:
        api.show_error(exc)
        return

    st.metric("Answers scored (Reading, Listening, Vocab)", data["total_attempts"])
    tabs = st.tabs(["By module", "By skill", "By question type", "Writing & Speaking"])
    with tabs[0]:
        _table(data.get("by_module", {}), "module")
    with tabs[1]:
        _table(data["by_skill_tag"], "skill")
    with tabs[2]:
        _table(data["by_question_type"], "question type")
    with tabs[3]:
        for key, label in (("writing_bands", "Writing"), ("speaking_bands", "Speaking")):
            points = data.get(key, [])
            st.subheader(f"{label} band trend (estimates)")
            if not points:
                st.caption("No graded attempts yet.")
                continue
            frame = pd.DataFrame(points)
            frame["created_at"] = pd.to_datetime(frame["created_at"])
            st.line_chart(frame.set_index("created_at")["overall_band"])
