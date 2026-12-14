"""Speaking Part 1/2: record in the browser, ASR + fluency metrics + rubric estimate."""

from typing import Any

import api
import streamlit as st

from views.feedback import show_rubric
from views.ui import empty_state, page_header


def _prompt_card(prompt: dict[str, Any]) -> None:
    with st.container(border=True):
        st.markdown(f":blue-badge[{prompt['topic']}] :gray-badge[Part {prompt.get('part', '?')}]")
        st.subheader(prompt["prompt_text"])
        if prompt["cue_points"]:
            st.markdown("You should say:\n" + "\n".join(f"- {c}" for c in prompt["cue_points"]))
        st.caption(
            f"Preparation: {prompt['prep_seconds']} s · "
            f"Speak for up to {prompt['max_speak_seconds']} s. "
            "Pronunciation is not scored in this version."
        )


def _submit(learner: int, prompt_id: str, audio: Any) -> None:
    name = getattr(audio, "name", None) or "recording.wav"
    if "." not in name:
        name += ".wav"
    with st.spinner("Transcribing and grading… (the first run loads the speech model)"):
        try:
            st.session_state[f"s_fb_{prompt_id}"] = api.post(
                "/speaking/submit",
                data={"learner_id": str(learner), "prompt_id": prompt_id},
                files={"audio": (name, audio.getvalue(), audio.type or "audio/wav")},
            )
        except api.ApiError as exc:
            api.show_error(exc)


def _show_feedback(feedback: dict[str, Any]) -> None:
    with st.container(border=True):
        st.markdown("**:material/record_voice_over: Transcript (automatic)**")
        st.write(feedback["transcript"])
    m = feedback["metrics"]
    cols = st.columns(5)
    cols[0].metric("Words / min", m["words_per_minute"], border=True)
    cols[1].metric("Pauses ≥0.5 s", m["pause_count"], border=True)
    cols[2].metric("Longest pause", f"{m['longest_pause_seconds']} s", border=True)
    cols[3].metric("Fillers", m["filler_count"], border=True)
    cols[4].metric("Variety (TTR)", m["type_token_ratio"], border=True)
    show_rubric(feedback, "Speaking (partial: no pronunciation)")


def render() -> None:
    page_header(
        "Speaking",
        "Record an answer in the browser; get a transcript, fluency measures and rubric feedback.",
        icon="mic",
    )
    learner = api.require_learner()
    c1, c2 = st.columns([1, 3], vertical_alignment="bottom")
    part = (
        c1.segmented_control(
            "Part", [1, 2], default=1, format_func=lambda p: f"Part {p}", key="s_part"
        )
        or 1
    )
    try:
        prompts = api.get("/speaking/prompts", part=part)
    except api.ApiError as exc:
        api.show_error(exc)
        return
    if not prompts:
        empty_state("No prompts for this part.")
        return

    by_id = {p["prompt_id"]: p for p in prompts}
    prompt_id = c2.selectbox(
        "Question",
        list(by_id),
        format_func=lambda i: f"{by_id[i]['topic']}: {by_id[i]['prompt_text'][:60]}",
    )
    prompt = by_id[prompt_id]

    left, right = st.columns([3, 2], gap="large")
    with left:
        _prompt_card(prompt)
    with right, st.container(border=True):
        recording = st.audio_input("Record your answer", key=f"rec_{prompt_id}")
        upload = st.file_uploader(
            "…or upload a recording", type=["wav", "mp3", "m4a", "webm", "ogg"]
        )
        audio = recording or upload
        if audio is not None and st.button(
            "Get feedback", type="primary", icon=":material/send:", width="stretch"
        ):
            _submit(learner, prompt_id, audio)

    feedback = st.session_state.get(f"s_fb_{prompt_id}")
    if feedback:
        st.divider()
        _show_feedback(feedback)
