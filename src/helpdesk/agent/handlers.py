import asyncio
import re

from collections.abc import Callable
from datetime import datetime, timezone

from fastmcp.exceptions import ToolError

from src.helpdesk.agent.state import (
    AgentResponse,
)

from src.helpdesk.mcp.client import (
    create_mcp_client,
)

from src.helpdesk.rag.pipeline import (
    ask_policy_question,
)

OTHER_PERSON_PATTERN = re.compile(

    # "my manager", "my colleague"
    r"\bmy (?:\w+ )?(?:manager|boss|colleague|coworker|"
    r"co-worker|teammate|friend|team|report|lead)\b"

    # "Rahul's", but not "what's" or "today's"
    r"|\b(?!(?:what|how|it|that|there|here|let|who|when|"
    r"today|year|month|company)[\'\u2019]s\b)"
    r"[a-z]+[\'\u2019]s\b",

    re.IGNORECASE,
)

OWN_RECORD_PATTERN = re.compile(

    r"\b(my|mine|i|i[\'\u2019](?:ve|m|d|ll))\b",

    re.IGNORECASE,
)


def requested_years(
    text: str,
) -> set[int]:

    years = {
        int(value)
        for value in re.findall(
            r"\b(20\d{2})\b",
            text,
        )
    }

    current = datetime.now(timezone.utc).year

    # "Carry leave to next year" asks about this year's
    # balance, so only "last year" is interpreted.

    if re.search(r"\b(last|previous) year\b", text):

        years.add(current - 1)

    return years


ALLOWED_TOOLS = {

    "get_my_profile",

    "get_my_leave_balance",

    "get_employee_leave_balance",
}

async def _call_mcp_async(
    access_token: str,
    tool_name: str,
    arguments: dict,
) -> dict:

    if tool_name not in ALLOWED_TOOLS:

        raise PermissionError(
            "Tool is not allowed."
        )

    async with create_mcp_client(
        access_token
    ) as client:

        result = await client.call_tool(
            tool_name,
            arguments,
        )

        if result.is_error:

            raise RuntimeError(
                "MCP tool request failed."
            )

        data = result.structured_content

        if data is None:

            data = result.data

        if hasattr(data, "model_dump"):

            data = data.model_dump(
                mode="json"
            )

        # Some tool results wrap their
        # returned object in a result field.

        if (
            isinstance(data, dict)
            and set(data) == {"result"}
            and isinstance(
                data["result"], dict
            )
        ):

            data = data["result"]

        if not isinstance(data, dict):

            raise ValueError(
                "Invalid MCP response format."
            )

        return data

def call_mcp(
    access_token: str,
    tool_name: str,
    arguments: dict,
) -> dict:

    return asyncio.run(
        _call_mcp_async(
            access_token,
            tool_name,
            arguments,
        )
    )

def create_policy_handler(
    *,
    access_token: str,
    embeddings,
    rerank_model,
    generation_model,
    verification_model,
):

    def handler(
        question: str,
    ) -> AgentResponse:

        result = ask_policy_question(

            access_token=access_token,

            question=question,

            embeddings=embeddings,

            rerank_model=rerank_model,

            generation_model=generation_model,

            verification_model=verification_model,
        )

        return AgentResponse(

            status=result.status,

            answer=result.answer,

            citations=tuple(
                citation.citation_id
                for citation
                in result.citations
            ),

            # In the same order as the citations.
            sources=tuple(
                f"{citation.policy_title} "
                f"v{citation.version_number}, "
                f"section "
                f"{citation.section_title.split(' > ')[-1]}"
                for citation
                in result.citations
            ),
        )

    return handler

def create_employee_handler(
    *,
    access_token: str,
    employee_id: str,
    tool_caller: Callable = call_mcp,
):

    employee_id = employee_id.upper()

    def clarify():

        return AgentResponse(
            status="clarification_required",
            answer=(
                "Please say whether you want a "
                "profile or a leave balance. For "
                "another employee, use their "
                "employee ID, for example E102."
            ),
        )

    def handler(
        question: str,
    ) -> AgentResponse:

        text = question.lower()

        identifiers = set(
            re.findall(
                r"\bE\d+\b",
                question.upper(),
            )
        )

        if len(identifiers) > 1:
            return clarify()

        if identifiers:

            target = next(
                iter(identifiers)
            )

            if not re.fullmatch(
                r"E\d{3}",
                target,
            ):

                return clarify()

        elif OTHER_PERSON_PATTERN.search(text):

            # Never answer a question about another
            # person with the caller's own record.

            return clarify()

        elif OWN_RECORD_PATTERN.search(text):

            target = employee_id

        else:

            return clarify()

        profile_request = bool(
            re.search(
                r"\b(profile|department|"
                r"name)\b",
                text,
            )
        )

        leave_request = bool(
            re.search(
                r"\b(leaves?|vacation|pto)\b",
                text,
            )
        )

        if profile_request and leave_request:

            return clarify()

        if not (
            profile_request
            or leave_request
        ):

            return clarify()

        years = requested_years(text)

        if len(years) > 1:

            return clarify()

        year = next(iter(years), None)

        try:

            if profile_request:

                if target != employee_id:

                    return AgentResponse(
                        status="access_denied",
                        answer=(
                            "Only your own profile "
                            "can be accessed."
                        ),
                    )

                tool = "get_my_profile"

                data = tool_caller(
                    access_token,
                    tool,
                    {},
                )

                if (
                    data.get("employee_id")
                    != employee_id
                ):

                    raise ValueError(
                        "Employee identity mismatch."
                    )

                name = data["full_name"]

                department = data["department"]

                if not all(
                    isinstance(value, str)
                    and 0 < len(value) <= 150
                    for value
                    in [name, department]
                ):

                    raise ValueError(
                        "Invalid profile data."
                    )

                answer = (
                    f"Employee: {employee_id}\n"
                    f"Name: {name}\n"
                    f"Department: {department}"
                )

            else:

                if target == employee_id:

                    tool = "get_my_leave_balance"

                    arguments = {}

                else:

                    tool = (
                        "get_employee_leave_balance"
                    )

                    arguments = {
                        "employee_id": target,
                    }

                if year is not None:

                    arguments["year"] = year

                data = tool_caller(
                    access_token,
                    tool,
                    arguments,
                )

                if (
                    data.get("employee_id")
                    != target
                ):

                    raise ValueError(
                        "Employee identity mismatch."
                    )

                if (
                    year is not None
                    and data.get("year") != year
                ):

                    raise ValueError(
                        "Leave year mismatch."
                    )

                balances = data["balances"]

                if not isinstance(
                    balances, list
                ):

                    raise ValueError(
                        "Invalid leave records."
                    )

                requested_types = set(
                    re.findall(
                        r"\b(annual|casual|sick)\b",
                        text,
                    )
                )

                lines = []

                for record in balances:

                    leave_type = record[
                        "leave_type"
                    ]

                    if leave_type not in {
                        "annual",
                        "casual",
                        "sick",
                    }:

                        raise ValueError(
                            "Unknown leave type."
                        )

                    if (
                        requested_types
                        and leave_type
                        not in requested_types
                    ):

                        continue

                    total = record[
                        "total_days"
                    ]

                    used = record[
                        "used_days"
                    ]

                    remaining = record[
                        "remaining_days"
                    ]

                    if not all(
                        type(value) is int
                        and value >= 0
                        for value in [
                            total,
                            used,
                            remaining,
                        ]
                    ):

                        raise ValueError(
                            "Invalid leave values."
                        )

                    if (
                        total - used
                        != remaining
                    ):

                        raise ValueError(
                            "Inconsistent leave data."
                        )

                    lines.append(
                        f"{leave_type.title()} leave: "
                        f"{remaining} days remaining "
                        f"(allocated: {total}, "
                        f"used: {used})."
                    )

                if not lines:

                    return AgentResponse(
                        status="not_found",
                        answer=(
                            "No matching leave "
                            "records were found."
                        ),
                        tools_used=(tool,),
                    )

                answer = "\n".join(
                    [
                        f"Employee: {target}",
                        *(
                            [f"Year: {year}"]
                            if year is not None
                            else []
                        ),
                        *lines,
                    ]
                )

            return AgentResponse(
                status="supported",
                answer=answer,
                tools_used=(tool,),
            )

        except ToolError as exc:

            # The MCP server only sends fixed,
            # sanitized messages.

            if str(exc).startswith("Access denied"):

                return AgentResponse(
                    status="access_denied",
                    answer=(
                        "Access denied. You can only "
                        "view employee records that "
                        "your role allows."
                    ),
                    tools_used=(tool,),
                )

            return AgentResponse(
                status="service_error",
                answer=(
                    "The employee records service "
                    "is temporarily unavailable."
                ),
            )

        except Exception:

            return AgentResponse(
                status="service_error",
                answer=(
                    "Unable to retrieve these "
                    "records. Access may be "
                    "restricted or the service "
                    "may be unavailable."
                ),
            )

    return handler