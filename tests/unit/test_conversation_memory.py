import pytest

from src.helpdesk.agent.memory import (
    ConversationMemory,
)

from src.helpdesk.agent.state import (
    AgentResponse,
)


ANNUAL_QUESTION = (

    "How many annual leave days "

    "do I have remaining?"
)


def supported_response():

    return AgentResponse(

        status="supported",

        answer="Annual leave: 16 days remaining.",

        tools_used=(
            "get_my_leave_balance",
        ),
    )


def initialize_memory():

    memory = ConversationMemory()

    memory.remember(

        question=ANNUAL_QUESTION,

        intent="employee",

        response=supported_response(),
    )

    return memory


@pytest.mark.parametrize(

    "question,leave_type",

    [

        ("What about casual leave?", "casual"),

        ("And sick leave?", "sick"),

        ("How about my annual leave?", "annual"),
    ],
)
def test_resolves_leave_followups(
    question,
    leave_type,
):

    memory = initialize_memory()

    resolved = memory.resolve(question)

    assert resolved.context_used

    assert resolved.question == (

        f"How many {leave_type} "

        "leave days do I have remaining?"
    )


def test_question_without_context():

    memory = ConversationMemory()

    result = memory.resolve(

        "What about casual leave?"
    )

    assert not result.context_used

    assert result.question == (

        "What about casual leave?"
    )


def test_annual_carry_forward_followup():

    memory = initialize_memory()

    result = memory.resolve(

        "Can I carry them forward?"
    )

    assert result.context_used

    assert result.question == (

        "Can I carry forward "

        "my remaining annual leave?"
    )


def test_sessions_have_independent_memory():

    first = initialize_memory()

    second = ConversationMemory()

    assert first.resolve(

        "And sick leave?"

    ).context_used

    assert not second.resolve(

        "And sick leave?"

    ).context_used


def test_memory_clear():

    memory = initialize_memory()

    memory.clear()

    assert not memory.resolve(

        "And sick leave?"

    ).context_used


@pytest.mark.parametrize(

    "status",

    [

        "blocked",

        "access_denied",

        "service_error",

        "model_error",

        "awaiting_confirmation",
    ],
)
def test_failed_response_clears_memory(
    status,
):

    memory = initialize_memory()

    memory.remember(

        question=ANNUAL_QUESTION,

        intent="employee",

        response=AgentResponse(

            status=status,

            answer="Unavailable.",
        ),
    )

    assert not memory.resolve(

        "And sick leave?"

    ).context_used


def test_no_memory_from_policy_answer():

    memory = ConversationMemory()

    memory.remember(

        question=ANNUAL_QUESTION,

        intent="policy",

        response=AgentResponse(

            status="supported",

            answer="General annual leave policy.",
        ),
    )

    assert not memory.resolve(

        "And sick leave?"

    ).context_used


def test_no_memory_without_mcp_evidence():

    memory = ConversationMemory()

    memory.remember(

        question=ANNUAL_QUESTION,

        intent="employee",

        response=AgentResponse(

            status="supported",

            answer="Annual leave details.",
        ),
    )

    assert not memory.resolve(

        "And sick leave?"

    ).context_used


def test_unrelated_question_unchanged():

    memory = initialize_memory()

    question = "How do I reset my VPN password?"

    result = memory.resolve(question)

    assert result.question == question

    assert not result.context_used


def test_ticket_confirmation_not_resolved():

    memory = initialize_memory()

    result = memory.resolve(

        "Confirm ticket."
    )

    assert not result.context_used


def test_nonannual_leave_not_rewritten_to_annual():

    memory = ConversationMemory()

    memory.remember(

        question=(

            "How many sick leave days "

            "do I have remaining?"
        ),

        intent="employee",

        response=supported_response(),
    )

    result = memory.resolve(

        "Can I carry them forward?"
    )

    assert not result.context_used