from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from streamlit.testing.v1 import AppTest

from src.helpdesk.agent import runtime as runtime_module
from src.helpdesk.agent import ticket_decision
from src.helpdesk.agent.state import (
    AgentResponse,
    TicketPreview,
)
from src.helpdesk.agent.ticket_decision import decide_ticket
from src.helpdesk.security import sessions


APP = str(Path(__file__).resolve().parents[2] / "app.py")

TICKET_ID = "18028dd0-8869-4230-8730-ec211cb6dd2a"

DRAFT = TicketPreview(
    draft_id="5b2f1d0e-55aa-4f6b-9a39-0a3a5d8f7c11",
    employee_id="E102",
    title="Broken laptop",
    description="Broken laptop",
    category="it",
    priority="medium",
    expires_at=(
        datetime.now(timezone.utc) + timedelta(minutes=15)
    ),
)

EMPLOYEE = SimpleNamespace(
    employee_id="E102",
    full_name="Demo Employee",
    department="Engineering",
)


class FakeRuntime:

    response = AgentResponse(
        status="supported",
        answer="At most *10* days. [HR-LEAVE:v1:c4]",
        citations=("HR-LEAVE:v1:c4",),
        sources=("Annual Leave Policy v1, section 4.2",),
    )

    def ask(self, question):

        return SimpleNamespace(
            response=self.response,
            latency_seconds=1.2,
        )

    def clear_memory(self):

        pass


@pytest.fixture
def app(monkeypatch):

    def login(employee_id, password):

        if password != "correct":

            raise ValueError("Wrong password")

        return "token"

    monkeypatch.setenv("GOOGLE_API_KEY", "fictional")

    monkeypatch.setattr(sessions, "login_employee", login)

    monkeypatch.setattr(
        sessions, "logout_employee", lambda token: None
    )

    monkeypatch.setattr(
        sessions, "validate_session", lambda token: EMPLOYEE
    )

    monkeypatch.setattr(
        runtime_module,
        "create_helpdesk_runtime",
        lambda token: FakeRuntime(),
    )

    return AppTest.from_file(APP, default_timeout=30)


def sign_in(app, password="correct"):

    app.run()

    app.text_input[0].set_value("E102")

    app.text_input[1].set_value(password)

    return app.button[0].click().run()


def page_text(app):

    return "\n".join(
        element.value
        for element in [*app.markdown, *app.caption]
    )


def test_wrong_password_is_rejected(app):

    sign_in(app, "wrong")

    assert not app.exception

    assert "Sign-in failed" in app.error[0].value

    assert "token" not in app.session_state


def test_answer_shows_sources(app):

    sign_in(app)

    app.chat_input[0].set_value("Carry forward?").run()

    assert not app.exception

    text = page_text(app)

    # Text from the answer is not treated as markup.

    assert "At most \\*10\\* days. (1)" in text

    assert "Annual Leave Policy" in text


def test_ticket_needs_a_button_press(app, monkeypatch):

    decisions = []

    monkeypatch.setattr(
        FakeRuntime,
        "response",
        AgentResponse(
            status="awaiting_confirmation",
            answer="Please review and confirm.",
            ticket_draft=DRAFT,
        ),
    )

    def decide(token, draft, decision):

        decisions.append((draft.draft_id, decision))

        return TICKET_ID

    monkeypatch.setattr(
        ticket_decision, "decide_ticket", decide
    )

    sign_in(app)

    app.chat_input[0].set_value("Broken laptop").run()

    assert decisions == []

    next(
        button
        for button in app.button
        if button.label == "Create ticket"
    ).click().run()

    assert not app.exception

    assert decisions == [(DRAFT.draft_id, "confirm")]

    assert TICKET_ID in page_text(app)

    assert "Create ticket" not in [
        button.label for button in app.button
    ]


def ticket_result(**changes):

    return {
        "ticket_id": TICKET_ID,
        "draft_id": DRAFT.draft_id,
        "employee_id": "E102",
        "title": DRAFT.title,
        "description": DRAFT.description,
        "category": "it",
        "priority": "medium",
        "status": "open",
        **changes,
    }


def run_decision(decision="confirm", owner="E102", **changes):

    return decide_ticket(
        "token",
        DRAFT,
        decision,
        authorizer=lambda token: SimpleNamespace(
            employee_id=owner
        ),
        submit=lambda **kwargs: ticket_result(**changes),
    )


def test_decision_returns_ticket_id():

    assert run_decision() == TICKET_ID

    assert run_decision("cancel", status="cancelled") is None


@pytest.mark.parametrize(
    "changes",
    [
        {"owner": "E101"},
        {"title": "Something else"},
        {"status": "closed"},
    ],
)
def test_unexpected_ticket_rejected(changes):

    with pytest.raises(RuntimeError):

        run_decision(**changes)
