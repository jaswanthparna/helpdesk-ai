"""HelpDesk AI web app: chat, voice and ticket approval."""

import os
import re
import uuid

from datetime import datetime, timezone
from typing import Literal

from dotenv import load_dotenv

load_dotenv()

import streamlit as st  # noqa: E402

from src.helpdesk.agent.runtime import (  # noqa: E402
    create_helpdesk_runtime,
)
from src.helpdesk.agent.ticket_decision import (  # noqa: E402
    decide_ticket,
)
from src.helpdesk.security.sessions import (  # noqa: E402
    login_employee,
    logout_employee,
    validate_session,
)
from src.helpdesk.voice.synthesis import (  # noqa: E402
    SynthesisError,
    synthesize_answer,
)
from src.helpdesk.voice.transcription import (  # noqa: E402
    TranscriptionError,
    transcribe_audio,
)


SUGGESTIONS = {
    ":material/event: My leave balance":
        "How many leave days do I have left?",
    ":material/policy: Carry-forward rule":
        "What is the maximum number of annual leave days "
        "employees can carry forward?",
    ":material/key: VPN password reset":
        "What should I do if I forget my VPN password?",
    ":material/confirmation_number: Report a broken laptop":
        "Create an IT ticket for my broken laptop screen",
}

STATUS_LABELS = {
    "supported": ("Answered", "green"),
    "awaiting_confirmation": ("Needs your approval", "orange"),
    "clarification_required": ("Needs more detail", "orange"),
    "insufficient_evidence": ("Not in the policies", "orange"),
    "not_found": ("No record found", "orange"),
    "out_of_scope": ("Outside HR and IT", "gray"),
    "blocked": ("Blocked by guardrails", "red"),
    "output_blocked": ("Blocked by guardrails", "red"),
    "access_denied": ("Access denied", "red"),
}


def plain(text: str) -> str:
    """Show text literally, so an answer cannot add markup."""

    escaped = re.sub(
        r"([\\`*_{}\[\]<>#$|~!:])",
        r"\\\1",
        text,
    )

    return escaped.replace("\n", "  \n")


def number_citations(
    answer: str,
    citations: tuple[str, ...],
) -> str:
    """Replace citation IDs with the numbers in the source list."""

    for number, citation in enumerate(citations, start=1):

        answer = answer.replace(
            f"[{citation}]",
            f"({number})",
        )

    return answer


def add_message(role: str, text: str, **details) -> dict:

    message = {
        "id": uuid.uuid4().hex,
        "role": role,
        "text": text,
        **details,
    }

    st.session_state.messages.append(message)

    return message


def sign_out() -> None:

    token = st.session_state.get("token")

    try:

        if token:
            logout_employee(token)

    except Exception:

        # An expired token no longer needs revoking.
        pass

    st.session_state.clear()


def speak(text: str) -> bytes | None:

    try:

        return synthesize_answer(text)

    except SynthesisError as exc:

        st.toast(str(exc))

        return None


def answer_question(question: str, spoken: bool) -> None:

    add_message("user", question, spoken=spoken)

    result = st.session_state.runtime.ask(question)

    response = result.response

    text = number_citations(
        response.answer,
        response.citations,
    )

    add_message(
        "assistant",
        text,
        status=response.status,
        sources=response.sources,
        citations=response.citations,
        tools=response.tools_used,
        seconds=result.latency_seconds,
        draft=response.ticket_draft,
        audio=(
            speak(response.answer)
            if spoken or st.session_state.get("read_aloud")
            else None
        ),
        play=True,
    )


def resolve_draft(
    message: dict,
    decision: Literal["confirm", "cancel"],
) -> None:

    draft = message["draft"]

    message["draft"] = None

    try:

        ticket_id = decide_ticket(
            st.session_state.token,
            draft,
            decision,
        )

    except Exception:

        add_message(
            "assistant",
            "The ticket could not be verified. Ask "
            "\"show my tickets\" before trying again.",
        )

        return

    if ticket_id is None:

        add_message(
            "assistant",
            "Draft cancelled. No ticket was created.",
            tools=("cancel_ticket_draft",),
        )

        return

    add_message(
        "assistant",
        f"Ticket created and open.\nTicket ID: {ticket_id}",
        tools=("confirm_ticket",),
    )


def show_message(message: dict) -> None:

    with st.chat_message(message["role"]):

        if message.get("spoken"):

            st.caption(":material/mic: You said")

        st.markdown(plain(message["text"]))

        if message["role"] == "user":

            return

        for number, (source, citation) in enumerate(
            zip(
                message.get("sources", ()),
                message.get("citations", ()),
                strict=False,
            ),
            start=1,
        ):

            st.caption(
                f":material/description: ({number}) "
                f"{plain(source)} · `{citation}`"
            )

        if message.get("audio"):

            # Play a new answer once, not on every rerun.

            st.audio(
                message["audio"],
                format="audio/wav",
                autoplay=message.pop("play", False),
                alt="Spoken answer",
            )

        draft = message.get("draft")

        if draft is not None:

            if draft.expires_at <= datetime.now(timezone.utc):

                st.caption("This draft has expired.")

            else:

                with st.container(horizontal=True):

                    st.button(
                        "Create ticket",
                        type="primary",
                        icon=":material/check:",
                        key=f"confirm_{message['id']}",
                        on_click=resolve_draft,
                        args=(message, "confirm"),
                    )

                    st.button(
                        "Cancel",
                        key=f"cancel_{message['id']}",
                        on_click=resolve_draft,
                        args=(message, "cancel"),
                    )

        with st.container(horizontal=True):

            if status := message.get("status"):

                label, color = STATUS_LABELS.get(
                    status,
                    ("Temporarily unavailable", "red"),
                )

                st.badge(label, color=color)

            for tool in message.get("tools", ()):

                st.badge(
                    f"MCP: {tool}",
                    icon=":material/build:",
                    color="blue",
                )

            if seconds := message.get("seconds"):

                st.caption(f"{seconds:.1f} s")


def show_login() -> None:

    st.title("HelpDesk AI")

    st.write("Ask HR and IT questions by typing or speaking.")

    with st.form("login"):

        employee_id = st.text_input(
            "Employee ID",
            placeholder="E102",
        )

        password = st.text_input(
            "Password",
            type="password",
        )

        submitted = st.form_submit_button(
            "Sign in",
            type="primary",
            width="stretch",
        )

    st.caption(
        "Demo accounts: E101 (HR admin), E102 (employee), "
        "E103 (IT support), E104 (developer). The password "
        "is DEMO_PASSWORD from your .env file. "
        "All people and policies are fictional."
    )

    if not submitted:
        return

    try:

        token = login_employee(
            employee_id.strip().upper(),
            password,
        )

    except Exception:

        st.error("Sign-in failed. Check the ID and password.")

        return

    try:

        runtime = create_helpdesk_runtime(token)

    except Exception:

        logout_employee(token)

        st.error(
            "The assistant could not start. Check that "
            "GOOGLE_API_KEY is set."
        )

        return

    st.session_state.token = token
    st.session_state.runtime = runtime
    st.session_state.messages = []

    st.rerun()


def show_sidebar(employee) -> None:

    with st.sidebar:

        st.subheader(employee.full_name)

        st.caption(
            f"{employee.employee_id} · {employee.department}"
        )

        st.toggle(
            "Read typed answers aloud",
            key="read_aloud",
            help=(
                "Spoken questions are always answered aloud. "
                "Speech is processed on this computer."
            ),
        )

        if st.button("New conversation", width="stretch"):

            st.session_state.messages = []

            st.session_state.runtime.clear_memory()

            st.rerun()

        if st.button("Sign out", width="stretch"):

            sign_out()

            st.rerun()


def show_chat() -> None:

    try:

        employee = validate_session(st.session_state.token)

    except Exception:

        sign_out()

        st.session_state.notice = (
            "Your session has expired. Please sign in again."
        )

        st.rerun()

    show_sidebar(employee)

    st.title("HelpDesk AI")

    submission = st.chat_input(
        "Ask an HR or IT question, or use the microphone",
        accept_audio=True,
        max_chars=2000,
        submit_mode="disable",
    )

    question = submission.text if submission else None

    recording = submission.audio if submission else None

    if not st.session_state.messages:

        slot = st.empty()

        choice = slot.pills(
            "Try asking",
            list(SUGGESTIONS),
        )

        if choice and not submission:

            question = SUGGESTIONS[choice]

        if question or recording:

            slot.empty()

    for message in st.session_state.messages:

        show_message(message)

    if recording:

        try:

            with st.spinner("Listening to your question..."):

                question = transcribe_audio(
                    recording.getvalue()
                ).text

        except TranscriptionError as exc:

            st.error(str(exc))

            return

    if question:

        with st.chat_message("user"):

            st.markdown(plain(question))

        with st.spinner("Checking policies and records..."):

            answer_question(
                question,
                spoken=recording is not None,
            )

        st.rerun()


st.set_page_config(
    page_title="HelpDesk AI",
    page_icon=":material/support_agent:",
)

if notice := st.session_state.pop("notice", None):

    st.warning(notice)

if not os.getenv("GOOGLE_API_KEY"):

    st.error("GOOGLE_API_KEY is not set in .env.")

    st.stop()

if "token" in st.session_state:

    show_chat()

else:

    show_login()
