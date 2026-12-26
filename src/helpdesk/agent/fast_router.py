import re

from src.helpdesk.agent.router import (
    classify_intent,
    Intent,
)

from src.helpdesk.agent.mixed import (
    is_carry_forward_request,
)

from src.helpdesk.agent.ticket_handler import (
    is_ticket_request,
)
EMPLOYEE_PATTERNS = [

    r"how many "
    r"(?:(?:annual|casual|sick) )?"
    r"leave(?: days|s)? "
    r"do i "
    r"(?:personally )?"
    r"have(?: left| remaining)?",

    r"(?:show(?: me)?|check) "
    r"my leave balance",

    r"what department do i work in",

    r"(?:show(?: me)?|check) "
    r"my profile",

    r"(?:show(?: me)?|check) "
    r"e\d{3}'s leave balance",
]


POLICY_PATTERNS = [

    r"can i transfer unused "
    r"vacation days to next year",

    r"how do i reset my "
    r"(?:forgotten )?vpn password",

    r"what is the "
    r"(?:annual leave|leave|"
    r"remote work|wfh|"
    r"reimbursement|password|"
    r"vpn|laptop replacement) policy",

    r"how many annual leave days "
    r"do employees get",

    r"when can i replace "
    r"my company laptop",

    r"how long do i have to submit "
    r"my expense reimbursement claim",

    r"what is the company's "
    r"overseas relocation allowance",
]


def route_request(
    question: str,
    model,
) -> Intent:

    normalized = (
        question.strip()
        .lower()
        .rstrip("?.!")
    )
    if is_ticket_request(question):

        return "ticket"

    if is_carry_forward_request(
        question
    ):

        return "mixed"

    if any(
        re.fullmatch(
            pattern,
            normalized,
        )
        for pattern
        in EMPLOYEE_PATTERNS
    ):

        return "employee"

    if any(
        re.fullmatch(
            pattern,
            normalized,
        )
        for pattern
        in POLICY_PATTERNS
    ):

        return "policy"

    return classify_intent(
        question,
        model,
    )