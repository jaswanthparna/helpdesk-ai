import re

from dataclasses import dataclass

from src.helpdesk.agent.state import (
    AgentResponse,
)


OWN_LEAVE_PATTERN = re.compile(

    r"how many "

    r"(annual|casual|sick) "

    r"leave(?: days|s)? "

    r"do i "

    r"(?:personally )?"

    r"have(?: remaining| left)?",

    re.IGNORECASE,
)


LEAVE_FOLLOWUP_PATTERN = re.compile(

    r"(?:what about|how about|and) "

    r"(?:my )?"

    r"(annual|casual|sick) leave(?: days|s)?",

    re.IGNORECASE,
)


CARRY_FORWARD_PATTERN = re.compile(

    r"can i carry "

    r"(?:them|those days|these days|it) "

    r"forward",

    re.IGNORECASE,
)


@dataclass(frozen=True)
class ResolvedQuestion:

    question: str

    context_used: bool = False


def normalize_question(
    question: str,
) -> str:

    return " ".join(

        question.lower().strip().split()

    ).rstrip("?.!")


class ConversationMemory:

    """
    Store minimal conversational context.

    Never store:
    - Passwords
    - Access tokens
    - Employee records
    - Raw model prompts
    - Ticket confirmation data

    One memory instance belongs to
    one authenticated application session.
    """

    def __init__(self) -> None:

        self._last_leave_type: str | None = None

    def clear(self) -> None:

        self._last_leave_type = None

    def resolve(
        self,
        question: str,
    ) -> ResolvedQuestion:

        normalized = normalize_question(
            question
        )

        # Only use memory when the previous
        # successful conversation established
        # an authorized personal leave query.

        if self._last_leave_type is None:

            return ResolvedQuestion(
                question=question
            )

        leave_match = (
            LEAVE_FOLLOWUP_PATTERN.fullmatch(
                normalized
            )
        )

        if leave_match:

            leave_type = leave_match.group(1).lower()

            return ResolvedQuestion(

                question=(

                    f"How many {leave_type} "

                    "leave days do I have remaining?"
                ),

                context_used=True,
            )

        if (

            self._last_leave_type == "annual"

            and CARRY_FORWARD_PATTERN.fullmatch(
                normalized
            )
        ):

            return ResolvedQuestion(

                question=(

                    "Can I carry forward "

                    "my remaining annual leave?"
                ),

                context_used=True,
            )

        return ResolvedQuestion(
            question=question
        )

    def remember(
        self,
        question: str,
        intent: str,
        response: AgentResponse,
    ) -> None:

        # Never retain context from blocked,
        # failed or unauthorized operations.

        if response.status != "supported":

            self.clear()

            return

        # Only establish leave context after
        # a successful authorized MCP lookup.

        if (

            intent == "employee"

            and "get_my_leave_balance"
            in response.tools_used
        ):

            normalized = normalize_question(
                question
            )

            match = OWN_LEAVE_PATTERN.fullmatch(
                normalized
            )

            if match:

                self._last_leave_type = (

                    match.group(1).lower()
                )

                return

        # Unrelated requests reset the context.

        self.clear()