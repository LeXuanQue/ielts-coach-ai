"""Progress: accuracy per module / skill / question type, and Writing/Speaking band trends."""

from typing import Any

import altair as alt
import api
import pandas as pd
import streamlit as st

from views.ui import empty_state, page_header


def _table(buckets: dict[str, dict[str, float]], label: str) -> None:
    if not buckets:
        empty_state("No answers scored yet.")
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
    chart_col, table_col = st.columns([3, 2], gap="large")
    chart = (
        alt.Chart(frame.reset_index())
        .mark_bar(cornerRadiusEnd=4)
        .encode(
            x=alt.X("accuracy %:Q", scale=alt.Scale(domain=[0, 100]), title="accuracy %"),
            y=alt.Y(f"{label}:N", sort="-x", title=None),
            tooltip=[label, "attempts", "correct", "accuracy %"],
        )
    )
    chart_col.altair_chart(chart, width="stretch")
    table_col.dataframe(
        frame,
        width="stretch",
        column_config={
            "accuracy %": st.column_config.ProgressColumn(
                "accuracy %", min_value=0, max_value=100, format="%d%%"
            )
        },
    )


def _latest_band(points: list[dict[str, Any]]) -> str:
    return str(points[-1]["overall_band"]) if points else "–"


def _overview(data: dict[str, Any]) -> None:
    buckets = data.get("by_module", {})
    attempts = sum(v["attempts"] for v in buckets.values())
    correct = sum(v["correct"] for v in buckets.values())
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Answers scored (Reading, Listening, Vocab)", data["total_attempts"], border=True)
    c2.metric(
        "Overall accuracy", f"{round(correct / attempts * 100)}%" if attempts else "–", border=True
    )
    c3.metric(
        "Latest Writing band (est.)", _latest_band(data.get("writing_bands", [])), border=True
    )
    c4.metric(
        "Latest Speaking band (est.)", _latest_band(data.get("speaking_bands", [])), border=True
    )


def render() -> None:
    page_header(
        "Progress",
        "Where you are strong and where to practise next.",
        icon="insights",
    )
    learner = api.require_learner()
    try:
        data = api.get(f"/learners/{learner}/progress")
    except api.ApiError as exc:
        api.show_error(exc)
        return

    _overview(data)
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
            st.line_chart(frame.set_index("created_at")["overall_band"], y_label="band")
