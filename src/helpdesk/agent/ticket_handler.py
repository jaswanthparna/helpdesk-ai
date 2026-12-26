import re

from datetime import datetime, timezone
from uuid import UUID

from src.helpdesk.agent.state import (
    AgentResponse,
    TicketPreview,
)

from src.helpdesk.services.ticket_service import (
    TicketDraftResponse,
    TicketResponse,
)

from src.helpdesk.mcp.ticket_client import (
    call_ticket_agent_tool,
)


LIST_PATTERNS = (

    r"(?:show(?: me)?|list|check) "
    r"my (?:support )?tickets",

    r"what are my (?:support )?tickets",

    r"show my ticket history",

    r"my tickets",
)


CREATE_PATTERN = re.compile(

    r"^(?:"
    r"(?:please\s+|"
    r"(?:can|could|would)\s+you\s+(?:please\s+)?|"
    r"i\s+(?:want|need|would\s+like)\s+(?:you\s+)?to\s+)?"
    r"(?:create|raise|open|submit|file|log)\s+(?:me\s+)?"
    r"|i\s+(?:need|want)\s+"
    r")"
    r"(?:an?\s+)?"
    r"(?:(?P<priority>urgent|critical|high|medium|low)"
    r"(?:[\s-]+priority)?\s+)?"
    r"(?:(?P<category>it|hr|support|helpdesk)\s+)?"
    r"(?:support\s+)?"
    r"ticket\b"
    r"(?:\s+(?:for|about|regarding|because|saying|that)\b)?"
    r"[\s:,-]*(?P<issue>.*)$",

    re.IGNORECASE,
)


MANAGE_PATTERN = re.compile(

    r"\b(?:confirm|cancel|close|delete|update|"
    r"reopen|assign|status)\b",

    re.IGNORECASE,
)


IT_PATTERN = re.compile(

    r"\b(?:laptop|computer|desktop|monitor|"
    r"keyboard|mouse|screen|vpn|network|"
    r"internet|printer|software|hardware|"
    r"wifi|wi-fi|password|access|email|outlook|mfa|"
    r"headset|battery|charger|server|account|login)\b",

    re.IGNORECASE,
)


HR_PATTERN = re.compile(

    r"\b(?:leave|salary|payroll|"
    r"reimbursement|attendance|"
    r"timesheet|benefits|onboarding)\b",

    re.IGNORECASE,
)


INCIDENT_PATTERN = re.compile(

    r"^(?:my|the company)\s+"
    r".{2,160}"
    r"\b(?:broken|damaged|not working|"
    r"failed|crashed|won't start|"
    r"cannot connect)\b.*$",

    re.IGNORECASE,
)


def normalize_question(
    question: str,
) -> str:

    return " ".join(

        question.strip().split()

    ).rstrip("?.!")


def is_ticket_list_request(
    question: str,
) -> bool:

    normalized = normalize_question(
        question
    ).lower()

    return any(

        re.fullmatch(
            pattern,
            normalized,
        )

        for pattern in LIST_PATTERNS
    )


def is_ticket_request(
    question: str,
) -> bool:

    normalized = normalize_question(
        question
    )

    if is_ticket_list_request(
        normalized
    ):

        return True

    if CREATE_PATTERN.fullmatch(
        normalized
    ):

        return True

    return bool(

        INCIDENT_PATTERN.fullmatch(
            normalized
        )

        and IT_PATTERN.search(
            normalized
        )
    )


def extract_ticket_fields(
    question: str,
) -> dict | None:

    normalized = normalize_question(
        question
    )

    match = CREATE_PATTERN.fullmatch(
        normalized
    )

    if match:

        issue = match.group("issue").strip()

    elif INCIDENT_PATTERN.fullmatch(
        normalized
    ):

        issue = normalized

    elif not MANAGE_PATTERN.search(normalized):

        # The router recognized a support request in the
        # employee's own words. The department check below
        # still applies, and nothing is submitted without
        # the employee's confirmation.

        issue = normalized

    else:

        return None

    if len(issue) < 5:

        return None

    if len(issue) > 2000:

        return None

    is_it = bool(
        IT_PATTERN.search(issue)
    )

    is_hr = bool(
        HR_PATTERN.search(issue)
    )

    # Explicitly requested department.

    explicit_category = (
        match.group("category")
        if match
        else None
    )

    if (explicit_category or "").lower() not in {"it", "hr"}:

        explicit_category = None

    priority = (
        (match.group("priority") if match else None)
        or "medium"
    ).lower()

    if priority == "urgent":

        priority = "high"

    if explicit_category:

        category = (
            explicit_category.lower()
        )

    elif is_it and not is_hr:

        category = "it"

    elif is_hr and not is_it:

        category = "hr"

    else:

        # Do not invent a department.

        return None

    title = issue[:120].strip()

    title = (
        title[0].upper()
        + title[1:]
    )

    return {

        "title": title,

        "description": issue,

        "category": category,

        "priority": priority,
    }


def create_ticket_handler(
    access_token: str,
    employee_id: str,
    tool_caller=call_ticket_agent_tool,
):

    def handler(
        question: str,
    ) -> AgentResponse:

        try:

            if is_ticket_list_request(
                question
            ):

                result = tool_caller(

                    access_token,

                    "list_my_tickets",

                    {},
                )

                records = result.get(
                    "tickets"
                )

                if not isinstance(
                    records,
                    list,
                ):

                    raise ValueError(
                        "Invalid ticket list."
                    )

                tickets = [

                    TicketResponse.model_validate(
                        item
                    )

                    for item in records
                ]

                for ticket in tickets:

                    if (
                        ticket.employee_id
                        != employee_id
                    ):

                        raise ValueError(
                            "Unexpected ticket owner."
                        )

                    UUID(ticket.ticket_id)

                if not tickets:

                    return AgentResponse(

                        status="supported",

                        answer=(
                            "You do not have any "
                            "confirmed support tickets."
                        ),

                        tools_used=(
                            "list_my_tickets",
                        ),
                    )

                lines = [

                    "Your support tickets:",
                ]

                for ticket in tickets[:10]:

                    lines.append(

                        f"- {ticket.title} "
                        f"| Status: {ticket.status} "
                        f"| ID: {ticket.ticket_id}"
                    )

                if len(tickets) > 10:

                    lines.append(
                        "Showing your 10 most "
                        "recent tickets."
                    )

                return AgentResponse(

                    status="supported",

                    answer="\n".join(lines),

                    tools_used=(
                        "list_my_tickets",
                    ),
                )

            fields = extract_ticket_fields(
                question
            )

            if fields is None:

                return AgentResponse(

                    status=(
                        "clarification_required"
                    ),

                    answer=(
                        "Please describe the issue "
                        "and whether it requires "
                        "HR or IT support."
                    ),
                )

            result = tool_caller(

                access_token,

                "create_ticket_draft",

                fields,
            )

            draft = (
                TicketDraftResponse
                .model_validate(result)
            )

            UUID(draft.draft_id)

            if (
                draft.employee_id
                != employee_id
            ):

                raise ValueError(
                    "Unexpected draft owner."
                )

            if draft.status != "pending":

                raise ValueError(
                    "Unexpected draft status."
                )

            if draft.expires_at <= datetime.now(
                timezone.utc
            ):

                raise ValueError(
                    "Expired ticket draft."
                )

            # Validate that the returned draft
            # matches the requested information.

            for name, value in fields.items():

                if getattr(
                    draft,
                    name,
                ) != value:

                    raise ValueError(
                        "Ticket draft data mismatch."
                    )

            preview = TicketPreview(

                draft_id=draft.draft_id,

                employee_id=draft.employee_id,

                title=draft.title,

                description=draft.description,

                category=draft.category,

                priority=draft.priority,

                expires_at=draft.expires_at,
            )

            answer = (

                "I have prepared a support "
                "ticket draft for you.\n\n"

                f"Title: {draft.title}\n"

                f"Description: {draft.description}\n"

                f"Category: "
                f"{draft.category.upper()}\n"

                f"Priority: {draft.priority}\n\n"

                "Please review and confirm. "

                "No support ticket has been "
                "created yet."
            )

            return AgentResponse(

                status="awaiting_confirmation",

                answer=answer,

                tools_used=(
                    "create_ticket_draft",
                ),

                ticket_draft=preview,
            )

        except Exception:

            return AgentResponse(

                status="service_error",

                answer=(
                    "The ticket request could "
                    "not be completed safely."
                ),
            )

    return handler