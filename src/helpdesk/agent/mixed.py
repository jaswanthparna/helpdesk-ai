import re

from collections.abc import Callable

from src.helpdesk.agent.state import (
    AgentResponse,
)


CARRY_FORWARD_PATTERNS = [

    r"(?:can|could|may) i "
    r"(?:carry (?:forward|over)|transfer|roll over) "
    r"my (?:(?:remaining|unused|leftover|left over) )?"
    r"(?:(?:annual|vacation) )?"
    r"(?:leaves?|days|vacation)"
    r"(?: (?:days|balance))?"
    r"(?: (?:to|into) (?:the )?next (?:calendar )?year)?",

    r"how many of my (?:remaining|unused) "
    r"(?:annual )?leave days "
    r"can i carry (?:forward|over)",
]


def is_carry_forward_request(
    question: str,
) -> bool:

    normalized = (
        question.strip()
        .lower()
        .rstrip("?.!")
    )

    return any(
        re.fullmatch(
            pattern,
            normalized,
        )
        for pattern in (
            CARRY_FORWARD_PATTERNS
        )
    )


def create_mixed_handler(
    *,
    policy_handler: Callable[
        [str], AgentResponse
    ],
    employee_handler: Callable[
        [str], AgentResponse
    ],
):

    def handler(
        question: str,
    ) -> AgentResponse:

        if not is_carry_forward_request(
            question
        ):

            return AgentResponse(
                status="clarification_required",
                answer=(
                    "Please specify which employee "
                    "record and company policy "
                    "you want to compare."
                ),
            )

        # Step 1: Fetch the employee's
        # own annual leave balance.

        employee_result = employee_handler(
            "How many annual leave days "
            "do I personally have remaining?"
        )

        if employee_result.status != "supported":

            return employee_result

        # Step 2: Ask a general policy question.
        # Personal employee records are not
        # forwarded to the external model.

        policy_result = policy_handler(
            "What is the annual leave "
            "carry-forward limit and what "
            "conditions or exceptions apply?"
        )

        if policy_result.status != "supported":

            return policy_result

        if not policy_result.citations:

            return AgentResponse(
                status="validation_failed",
                answer=(
                    "The policy answer does not "
                    "contain verified citations."
                ),
            )

        # Step 3: Combine the verified
        # results without another LLM call.

        answer = (

            "Your current annual leave balance:\n"

            f"{employee_result.answer}\n\n"

            "Applicable company policy:\n"

            f"{policy_result.answer}\n\n"

            "Your actual carry-forward entitlement "
            "depends on the applicable policy "
            "conditions and approval requirements."
        )

        return AgentResponse(

            status="supported",

            answer=answer,

            citations=policy_result.citations,

            sources=policy_result.sources,

            tools_used=(
                employee_result.tools_used
            ),
        )

    return handler