import os

from dotenv import load_dotenv

load_dotenv()

os.environ["LANGSMITH_TRACING"] = "false"
os.environ["LANGCHAIN_TRACING_V2"] = "false"

os.environ.setdefault(
    "RAG_EXTRACTIVE_FALLBACK_ENABLED",
    "true",
)

os.environ.setdefault(
    "RAG_REQUEST_BUDGET_SECONDS",
    "25",
)

os.environ.setdefault(
    "GEMINI_CHAT_TIMEOUT_SECONDS",
    "10",
)

os.environ.setdefault(
    "GEMINI_RERANK_TIMEOUT_SECONDS",
    "10",
)

import streamlit as st

from src.helpdesk.agent.runtime import (
    create_helpdesk_runtime,
)

from src.helpdesk.security.sessions import (
    login_employee,
    logout_employee,
    validate_session,
)

from src.helpdesk.voice.transcription import (
    transcribe_audio,
    TranscriptionError,
)

from src.helpdesk.voice.synthesis import (
    synthesize_policy_answer,
    can_synthesize,
    SynthesisError,
)


st.set_page_config(
    page_title="HelpDesk AI Voice",
    page_icon="🎙️",
    layout="centered",
)


def clear_session() -> None:

    token = st.session_state.get("access_token")

    try:

        if token:
            logout_employee(token)

    except Exception:

        st.warning(
            "Server-side logout could not be verified."
        )

    finally:

        st.session_state.clear()


def show_login() -> None:

    st.title("HelpDesk AI")

    st.caption("Secure employee voice assistant")

    if not os.getenv("GOOGLE_API_KEY"):

        st.error(
            "GOOGLE_API_KEY is not configured."
        )

        st.stop()

    with st.form(
        "login_form",
        clear_on_submit=True,
    ):

        employee_id = st.text_input(
            "Employee ID"
        )

        password = st.text_input(
            "Password",
            type="password",
        )

        submitted = st.form_submit_button(
            "Sign in",
            type="primary",
            use_container_width=True,
        )

    if submitted:

        token = None

        try:

            token = login_employee(
                employee_id.strip().upper(),
                password,
            )

            runtime = create_helpdesk_runtime(
                token
            )

            st.session_state.access_token = token
            st.session_state.runtime = runtime

        except Exception:

            if token:

                try:
                    logout_employee(token)
                except Exception:
                    pass

            st.error(
                "Login or initialization failed."
            )

            return

        st.rerun()


def show_voice_assistant() -> None:

    token = st.session_state.access_token

    runtime = st.session_state.runtime

    try:

        employee = validate_session(token)

    except Exception:

        clear_session()

        st.error(
            "Your session is unavailable or expired. "
            "Please sign in again."
        )

        st.stop()

    st.title("HelpDesk AI — Voice")

    st.caption(
        "Speak naturally. Get secure HR and IT assistance."
    )

    st.sidebar.subheader("Authenticated employee")

    st.sidebar.text(
        employee.employee_id
    )

    if st.sidebar.button("Clear conversation context"):

        runtime.clear_memory()

        st.sidebar.success("Context cleared.")

    if st.sidebar.button("Sign out"):

        clear_session()
        st.rerun()

    st.subheader("1. Record your question")

    recording = st.audio_input(
        "Record a question",
        sample_rate=16000,
    )

    if st.button(
        "Transcribe recording",
        disabled=recording is None,
    ):

        try:

            validate_session(token)

            with st.spinner(
                "Transcribing audio locally..."
            ):

                transcription = transcribe_audio(
                    recording.getvalue()
                )

            st.session_state["transcript"] = (
                transcription.text
            )

            st.success(
                "Transcription completed in "
                f"{transcription.processing_seconds:.2f}s"
            )

        except TranscriptionError as exc:

            st.error(str(exc))

        except Exception:

            st.error(
                "Transcription could not be completed."
            )

    st.subheader("2. Review your question")

    question = st.text_area(
        "Edit or review the transcript before sending.",
        key="transcript",
        max_chars=2000,
    )

    voice_consent = st.checkbox(
        "Allow supported demo policy answers to be sent "
        "to the online speech synthesis service.",
        value=False,
    )

    if st.button(
        "Ask HelpDesk AI",
        type="primary",
        disabled=not question.strip(),
        use_container_width=True,
    ):

        try:

            with st.spinner(
                "Processing your request securely..."
            ):

                result = runtime.ask(question)

            validate_session(token)

            response = result.response

            st.divider()

            st.subheader("3. HelpDesk AI response")

            st.text(response.answer)

            left, middle, right = st.columns(3)

            left.metric(
                "Intent",
                result.intent,
            )

            middle.metric(
                "Status",
                response.status,
            )

            right.metric(
                "Latency",
                f"{result.latency_seconds:.2f}s",
            )

            if result.context_used:

                st.info(
                    f"Context resolved: "
                    f"{result.resolved_question}"
                )

            if response.citations:

                st.subheader("Citations")

                for citation in response.citations:

                    st.text(citation)

            if response.tools_used:

                st.subheader("Tools executed")

                for tool in response.tools_used:

                    st.text(tool)

            if response.status == "awaiting_confirmation":

                st.warning(
                    "Ticket confirmation is not available "
                    "in this voice demonstration. "
                    "No voice input confirms a ticket."
                )

            if can_synthesize(
                intent=result.intent,
                status=response.status,
                tools_used=response.tools_used,
                consent=voice_consent,
            ):

                try:

                    validate_session(token)

                    with st.spinner(
                        "Generating spoken response..."
                    ):

                        audio = synthesize_policy_answer(
                            response.answer,
                            intent=result.intent,
                            status=response.status,
                            tools_used=response.tools_used,
                            consent=voice_consent,
                        )

                    validate_session(token)

                    st.audio(
                        audio,
                        format="audio/mp3",
                    )

                except SynthesisError:

                    st.warning(
                        "Voice output is unavailable. "
                        "The text answer remains available."
                    )

        except Exception:

            st.error(
                "The request could not be completed safely."
            )


def main() -> None:

    if "access_token" not in st.session_state:

        show_login()

    else:

        show_voice_assistant()


if __name__ == "__main__":

    main()