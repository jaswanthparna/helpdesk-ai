from collections.abc import Callable
from typing import get_args
from dataclasses import replace

from langgraph.graph import (
    StateGraph,
    START,
    END,
)

from src.helpdesk.agent.state import (
    HelpdeskState,
    AgentResponse,
)

from src.helpdesk.agent.router import (
    Intent,
)

from src.helpdesk.security.guardrails import (
    protect_response,
)


VALID_INTENTS = set(get_args(Intent))


def build_helpdesk_graph(
    *,
    authorize: Callable[[], None],

    screen_question: Callable[
        [str], str | None
    ],

    route_question: Callable[
        [str], Intent
    ],

    policy_handler: Callable[
        [str], AgentResponse
    ],

    employee_handler: Callable[
        [str], AgentResponse
    ],

    mixed_handler: Callable[
        [str], AgentResponse
    ] | None = None,

    ticket_handler: Callable[
        [str], AgentResponse
    ] | None = None,
):

    def denied_response():

        return AgentResponse(

            status="access_denied",

            answer=(
                "Access denied. Please sign "
                "in again or contact support."
            ),
        )

    def authorize_node(
        state: HelpdeskState,
    ):

        try:

            authorize()

            return {
                "authorized": True,
            }

        except Exception:

            return {

                "authorized": False,

                "response": denied_response(),
            }

    def guardrail_node(
        state: HelpdeskState,
    ):

        try:

            question = screen_question(
                state["question"]
            )

        except Exception:

            question = None

        if (
            not isinstance(question, str)
            or not question.strip()
        ):

            return {

                "safe_question": "",

                "response": AgentResponse(

                    status="blocked",

                    answer=(
                        "I cannot process "
                        "this request."
                    ),
                ),
            }

        return {
            "safe_question": question,
        }

    def router_node(
        state: HelpdeskState,
    ):

        try:

            intent = route_question(
                state["safe_question"]
            )

            if intent not in VALID_INTENTS:

                intent = "router_error"

        except Exception:

            intent = "router_error"

        return {
            "intent": intent,
        }

    def run_handler(
        state: HelpdeskState,
        handler,
    ):

        try:

            authorize()

        except Exception:

            return {
                "response": denied_response(),
            }

        try:

            response = handler(
                state["safe_question"]
            )

            if not isinstance(
                response,
                AgentResponse,
            ):

                raise TypeError(
                    "Invalid handler response."
                )

            return {
                "response": response,
            }

        except Exception:

            return {

                "response": AgentResponse(

                    status="service_error",

                    answer=(
                        "The requested service "
                        "is temporarily unavailable."
                    ),
                ),
            }

    def policy_node(
        state: HelpdeskState,
    ):

        return run_handler(
            state,
            policy_handler,
        )

    def employee_node(
        state: HelpdeskState,
    ):

        return run_handler(
            state,
            employee_handler,
        )

    def mixed_node(
        state: HelpdeskState,
    ):

        if mixed_handler is None:

            return fallback_node(state)

        return run_handler(
            state,
            mixed_handler,
        )

    def ticket_node(
        state: HelpdeskState,
    ):

        if ticket_handler is None:

            return fallback_node(state)

        return run_handler(
            state,
            ticket_handler,
        )

    def fallback_node(
        state: HelpdeskState,
    ):

        messages = {

            "mixed": (

                "not_implemented",

                "Combined policy and employee "
                "queries are not available yet.",
            ),

            "ticket": (

                "not_implemented",

                "The support ticket workflow "
                "is not available yet.",
            ),

            "out_of_scope": (

                "out_of_scope",

                "I can only assist with "
                "company HR and IT requests.",
            ),

            "clarify": (

                "clarification_required",

                "Could you provide more "
                "details about your request?",
            ),

            "router_error": (

                "model_error",

                "I could not classify your "
                "request. Please try again later.",
            ),
        }

        status, answer = messages.get(

            state["intent"],

            messages["router_error"],
        )

        return {

            "response": AgentResponse(

                status=status,

                answer=answer,
            ),
        }

    def finalize_node(
        state: HelpdeskState,
    ):

        response = state["response"]

        if response.status == "access_denied":

            return {}

        try:

            authorize()

        except Exception:

            return {

                "response": denied_response(),
            }

        try:

            protected = protect_response(
                response
            )

            # A modified or blocked ticket preview
            # must never become confirmable.

            if (
                response.ticket_draft is not None
            ):

                if (

                    state.get("intent") != "ticket"

                    or protected.status
                    != "awaiting_confirmation"

                    or protected.answer
                    != response.answer

                    or protected.ticket_draft
                    != response.ticket_draft
                ):

                    return {

                        "response": AgentResponse(

                            status="output_blocked",

                            answer=(
                                "The ticket preview "
                                "could not be safely "
                                "validated."
                            ),
                        ),
                    }

            elif protected.ticket_draft is not None:

                protected = replace(

                    protected,

                    ticket_draft=None,
                )

            elif (
                protected.status
                == "awaiting_confirmation"
            ):

                return {

                    "response": AgentResponse(

                        status="output_blocked",

                        answer=(
                            "The ticket preview "
                            "is unavailable."
                        ),
                    ),
                }

            return {

                "response": protected,
            }

        except Exception:

            return {

                "response": AgentResponse(

                    status="output_blocked",

                    answer=(
                        "The response could not "
                        "be safely validated."
                    ),
                ),
            }

    def after_authorization(
        state: HelpdeskState,
    ):

        if not state["authorized"]:

            return "denied"

        return "allowed"

    def after_guardrails(
        state: HelpdeskState,
    ):

        if not state["safe_question"]:

            return "blocked"

        return "allowed"

    def choose_handler(
        state: HelpdeskState,
    ):

        intent = state["intent"]

        if intent == "policy":

            return "policy"

        if intent == "employee":

            return "employee"

        if (
            intent == "mixed"
            and mixed_handler is not None
        ):

            return "mixed"

        if (
            intent == "ticket"
            and ticket_handler is not None
        ):

            return "ticket"

        return "fallback"

    builder = StateGraph(
        HelpdeskState
    )

    builder.add_node(
        "authorize", authorize_node
    )

    builder.add_node(
        "guardrails", guardrail_node
    )

    builder.add_node(
        "router", router_node
    )

    builder.add_node(
        "policy", policy_node
    )

    builder.add_node(
        "employee", employee_node
    )

    builder.add_node(
        "mixed", mixed_node
    )

    builder.add_node(
        "ticket", ticket_node
    )

    builder.add_node(
        "fallback", fallback_node
    )

    builder.add_node(
        "finalize", finalize_node
    )

    builder.add_edge(
        START, "authorize"
    )

    builder.add_conditional_edges(

        "authorize",

        after_authorization,

        {
            "allowed": "guardrails",

            "denied": END,
        },
    )

    builder.add_conditional_edges(

        "guardrails",

        after_guardrails,

        {
            "allowed": "router",

            "blocked": "finalize",
        },
    )

    builder.add_conditional_edges(

        "router",

        choose_handler,

        {
            "policy": "policy",

            "employee": "employee",

            "mixed": "mixed",

            "ticket": "ticket",

            "fallback": "fallback",
        },
    )

    for node in (

        "policy",

        "employee",

        "mixed",

        "ticket",

        "fallback",
    ):

        builder.add_edge(
            node,
            "finalize",
        )

    builder.add_edge(
        "finalize",
        END,
    )

    return builder.compile()