from typing import Literal
from uuid import UUID

from src.helpdesk.agent.state import TicketPreview

from src.helpdesk.mcp.ticket_client import (
    submit_ticket_decision,
)

from src.helpdesk.security.sessions import (
    validate_session,
)


def decide_ticket(
    access_token: str,
    draft: TicketPreview,
    decision: Literal["confirm", "cancel"],
    *,
    authorizer=validate_session,
    submit=submit_ticket_decision,
) -> str | None:
    """
    Carry out the employee's own button press or typed
    decision. This is never available to the model.

    Returns the ticket ID after a confirmation and
    None after a cancellation.
    """

    if authorizer(access_token).employee_id != draft.employee_id:

        raise RuntimeError(
            "Ticket ownership validation failed."
        )

    result = submit(
        access_token=access_token,
        draft_id=draft.draft_id,
        decision=decision,
    )

    # Recheck the session before releasing the result.

    authorizer(access_token)

    # The stored ticket must match what was reviewed.

    for field in (
        "draft_id",
        "employee_id",
        "title",
        "description",
        "category",
        "priority",
    ):

        if result.get(field) != getattr(draft, field):

            raise RuntimeError(
                "Ticket information mismatch."
            )

    expected_status = (
        "open" if decision == "confirm" else "cancelled"
    )

    if result.get("status") != expected_status:

        raise RuntimeError("Unexpected ticket status.")

    if decision == "cancel":

        return None

    return str(UUID(result["ticket_id"]))
