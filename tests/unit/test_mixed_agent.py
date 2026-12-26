import pytest

from src.helpdesk.agent.mixed import (
    create_mixed_handler,
)

from src.helpdesk.agent.state import (
    AgentResponse,
)

from src.helpdesk.agent.graph import (
    build_helpdesk_graph,
)

from src.helpdesk.agent.fast_router import (
    route_request,
)


QUESTION = (
    "Can I carry forward my "
    "remaining annual leave?"
)


def employee_success(question):

    return AgentResponse(
        status="supported",
        answer="16 annual leave days remaining.",
        tools_used=(
            "get_my_leave_balance",
        ),
    )


def policy_success(question):

    return AgentResponse(
        status="supported",
        answer="Maximum 10 days carry-forward.",
        citations=(
            "HR-LEAVE:v1:c4",
        ),
    )


def test_combined_answer():

    handler = create_mixed_handler(
        employee_handler=employee_success,
        policy_handler=policy_success,
    )

    response = handler(QUESTION)

    assert response.status == "supported"

    assert "16" in response.answer

    assert "10" in response.answer

    assert response.citations

    assert response.tools_used


def test_employee_failure_blocks_policy_call():

    def employee_failure(question):

        return AgentResponse(
            status="access_denied",
            answer="Access denied",
        )

    def unexpected_policy(question):

        pytest.fail(
            "Policy must not execute"
        )

    handler = create_mixed_handler(
        employee_handler=employee_failure,
        policy_handler=unexpected_policy,
    )

    result = handler(QUESTION)

    assert result.status == "access_denied"


def test_policy_failure_blocks_combined_answer():

    def policy_failure(question):

        return AgentResponse(
            status="model_error",
            answer="AI unavailable",
        )

    handler = create_mixed_handler(
        employee_handler=employee_success,
        policy_handler=policy_failure,
    )

    result = handler(QUESTION)

    assert result.status == "model_error"

    assert "16" not in result.answer


def test_missing_citations_rejected():

    def unsupported_policy(question):

        return AgentResponse(
            status="supported",
            answer="An unsupported policy claim",
        )

    handler = create_mixed_handler(
        employee_handler=employee_success,
        policy_handler=unsupported_policy,
    )

    result = handler(QUESTION)

    assert (
        result.status
        == "validation_failed"
    )


def test_unsupported_mixed_query_clarified():

    handler = create_mixed_handler(
        employee_handler=employee_success,
        policy_handler=policy_success,
    )

    result = handler(
        "Compare every employee's records"
    )

    assert (
        result.status
        == "clarification_required"
    )


def test_personal_records_not_sent_to_policy():

    def policy_handler(question):

        assert "16" not in question

        assert "E102" not in question

        return policy_success(question)

    handler = create_mixed_handler(
        employee_handler=employee_success,
        policy_handler=policy_handler,
    )

    assert (
        handler(QUESTION).status
        == "supported"
    )


def test_mixed_graph_route():

    handler = create_mixed_handler(
        employee_handler=employee_success,
        policy_handler=policy_success,
    )

    graph = build_helpdesk_graph(

        authorize=lambda: None,

        screen_question=lambda question: question,

        route_question=lambda question: "mixed",

        policy_handler=policy_success,

        employee_handler=employee_success,

        mixed_handler=handler,
    )

    result = graph.invoke(
        {"question": QUESTION}
    )

    assert result["intent"] == "mixed"

    assert (
        result["response"].status
        == "supported"
    )


def test_graph_output_protection():

    def leaking_handler(question):

        return AgentResponse(
            status="supported",
            answer="Email: demo@example.org",
        )

    graph = build_helpdesk_graph(

        authorize=lambda: None,

        screen_question=lambda question: question,

        route_question=lambda question: "policy",

        policy_handler=leaking_handler,

        employee_handler=employee_success,
    )

    result = graph.invoke(
        {"question": "Policy question"}
    )

    assert result["response"].status == "supported"

    assert result["response"].answer == (
        "Email: [REDACTED_EMAIL]"
    )


@pytest.mark.parametrize(
    "question,expected_intent",
    [
        (
            QUESTION,
            "mixed",
        ),
        (
            "How do I reset my "
            "forgotten VPN password?",
            "policy",
        ),
        (
            "Can I transfer unused "
            "vacation days to next year?",
            "policy",
        ),
        (
            "Show my leave balance",
            "employee",
        ),
        (
            "What department do I work in?",
            "employee",
        ),
    ],
)
def test_offline_fast_routing(
    question,
    expected_intent,
):

    class UnavailableModel:

        def with_structured_output(
            self,
            **kwargs,
        ):

            pytest.fail(
                "Gemini must not be called"
            )

    assert route_request(
        question,
        UnavailableModel(),
    ) == expected_intent