from datetime import datetime, timezone

import pytest

from fastmcp.exceptions import ToolError

from src.helpdesk.agent.handlers import (
    create_employee_handler,
)
from src.helpdesk.agent.mixed import (
    is_carry_forward_request,
)
from src.helpdesk.agent.ticket_handler import (
    extract_ticket_fields,
    is_ticket_request,
)


def make_handler():

    calls = []

    def tool(token, name, arguments):

        calls.append((name, arguments))

        return {
            "employee_id": arguments.get(
                "employee_id", "E102"
            ),
            "year": arguments.get("year", 2026),
            "balances": [
                {
                    "leave_type": "annual",
                    "total_days": 24,
                    "used_days": 8,
                    "remaining_days": 16,
                }
            ],
        }

    return calls, create_employee_handler(
        access_token="fictional",
        employee_id="E102",
        tool_caller=tool,
    )


@pytest.mark.parametrize(
    "question",
    [
        "How many leave days does E102 have left?",
        "Tell me my leave balance",
        "What's my leave balance?",
        "How many leave days do I have left?",
    ],
)
def test_own_leave_questions(question):

    calls, handler = make_handler()

    response = handler(question)

    assert "16 days remaining" in response.answer

    assert calls == [("get_my_leave_balance", {})]


@pytest.mark.parametrize(
    "question",
    [
        "Show me Rahul Sharma's leave balance",
        "How many leave days does my manager have?",
        "Give me Priya\u2019s leave balance",
        "Show me the leave balance for Rahul Sharma",
    ],
)
def test_other_person_never_gets_own_record(question):

    calls, handler = make_handler()

    assert (
        handler(question).status
        == "clarification_required"
    )

    assert calls == []


def test_requested_year_is_used():

    calls, handler = make_handler()

    response = handler(
        "How many leave days did I have in 2025?"
    )

    assert calls[0][1] == {"year": 2025}

    assert "Year: 2025" in response.answer


def test_last_year_is_used():

    calls, handler = make_handler()

    handler("What was my leave balance last year?")

    assert calls[0][1] == {
        "year": datetime.now(timezone.utc).year - 1
    }


def test_denied_record_is_reported_as_denied():

    def denied(token, name, arguments):

        raise ToolError(
            "Access denied: insufficient permission "
            "or unavailable session."
        )

    response = create_employee_handler(
        access_token="fictional",
        employee_id="E102",
        tool_caller=denied,
    )("Show me E101's leave balance")

    assert response.status == "access_denied"


@pytest.mark.parametrize(
    "question",
    [
        "Can I carry forward my leave?",
        "Can I carry over my unused annual leave?",
        "Can I carry forward my unused leave to next year?",
        "Can I transfer my remaining leave to next year?",
    ],
)
def test_carry_forward_phrasings(question):

    assert is_carry_forward_request(question)


@pytest.mark.parametrize(
    ("question", "category", "priority"),
    [
        (
            "Raise a high priority IT ticket for VPN outage",
            "it",
            "high",
        ),
        (
            "Create a critical IT ticket: whole office "
            "network down",
            "it",
            "critical",
        ),
        (
            "I need a ticket for my laptop battery",
            "it",
            "medium",
        ),
        (
            "Can you please open an urgent ticket about "
            "my salary being wrong",
            "hr",
            "high",
        ),
        ("My VPN password is not working", "it", "medium"),
    ],
)
def test_ticket_phrasings(question, category, priority):

    assert is_ticket_request(question)

    fields = extract_ticket_fields(question)

    assert fields["category"] == category

    assert fields["priority"] == priority


def test_existing_ticket_actions_do_not_create_drafts():

    assert extract_ticket_fields(
        "Cancel my laptop ticket"
    ) is None
