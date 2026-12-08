"""Speaking Part 1/2: record in the browser, ASR + fluency metrics + rubric estimate."""

import api
import streamlit as st

from views.feedback import show_rubric


def render() -> None:
    st.title("🎤 Speaking")
    learner = api.require_learner()
    part = st.radio("Part", [1, 2], horizontal=True, format_func=lambda p: f"Part {p}")
    try:
        prompts = api.get("/speaking/prompts", part=part)
    except api.ApiError as exc:
        api.show_error(exc)
        return
    if not prompts:
        st.info("No prompts for this part.")
        return

    by_id = {p["prompt_id"]: p for p in prompts}
    prompt_id = st.selectbox(
        "Question",
        list(by_id),
        format_func=lambda i: f"{by_id[i]['topic']}: {by_id[i]['prompt_text'][:60]}",
    )
    prompt = by_id[prompt_id]
    st.subheader(prompt["prompt_text"])
    if prompt["cue_points"]:
        st.markdown("You should say:\n" + "\n".join(f"- {c}" for c in prompt["cue_points"]))
    st.caption(
        f"Preparation: {prompt['prep_seconds']} s · "
        f"Speak for up to {prompt['max_speak_seconds']} s. "
        "Pronunciation is not scored in this version."
    )

    recording = st.audio_input("Record your answer", key=f"rec_{prompt_id}")
    upload = st.file_uploader("…or upload a recording", type=["wav", "mp3", "m4a", "webm", "ogg"])
    audio = recording or upload
    if audio is not None and st.button("Get feedback", type="primary"):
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

    feedback = st.session_state.get(f"s_fb_{prompt_id}")
    if feedback:
        st.markdown("**Transcript (automatic)**")
        st.write(feedback["transcript"])
        m = feedback["metrics"]
        cols = st.columns(5)
        cols[0].metric("Words / min", m["words_per_minute"])
        cols[1].metric("Pauses ≥0.5 s", m["pause_count"])
        cols[2].metric("Longest pause", f"{m['longest_pause_seconds']} s")
        cols[3].metric("Fillers", m["filler_count"])
        cols[4].metric("Variety (TTR)", m["type_token_ratio"])
        show_rubric(feedback, "Speaking (partial: no pronunciation)")
