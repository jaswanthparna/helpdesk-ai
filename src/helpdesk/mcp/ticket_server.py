import os
import argparse
import logging

from collections.abc import Callable
from typing import TypeVar, Literal

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError

from src.helpdesk.security.sessions import (
    validate_session,
)

from src.helpdesk.security.authorization import (
    AuthorizationError,
)

from src.helpdesk.security.tokens import (
    TokenError,
)

from src.helpdesk.services.ticket_service import (
    TicketError,
    TicketDraftResponse,
    TicketResponse,
    create_ticket_draft as draft_service,
    confirm_ticket_draft as confirm_service,
    cancel_ticket_draft as cancel_service,
    list_my_tickets as list_service,
)

logger = logging.getLogger(__name__)

T = TypeVar("T")

ServerMode = Literal["agent", "approval"]

def execute_ticket_operation(
    operation: Callable[[], T],
) -> T:

    try:

        return operation()

    except AuthorizationError:

        raise ToolError(
            "Access denied: insufficient permission."
        ) from None

    except TokenError:

        raise ToolError(
            "Session invalid or expired."
        ) from None

    except TicketError:

        raise ToolError(
            "Ticket draft is unavailable, expired "
            "or in an invalid state."
        ) from None

    except ValueError:

        raise ToolError(
            "Invalid or sensitive ticket information."
        ) from None

    except Exception:

        logger.error(
            "Ticket service operation failed."
        )

        raise ToolError(
            "The ticket service is unavailable."
        ) from None

def create_ticket_mcp_server(
    access_token: str,
    mode: ServerMode = "agent",
) -> FastMCP:

    """
    Create an MCP server bound to one
    authenticated employee session.

    Agent mode exposes drafting and reading.

    Approval mode exposes confirmation
    and cancellation to the trusted application.
    """

    if mode not in {"agent", "approval"}:

        raise ValueError(
            "Invalid ticket server mode."
        )

    validate_session(
        access_token
    )

    server = FastMCP(
        f"HelpDesk Tickets - {mode}"
    )

    if mode == "agent":

        @server.tool
        def create_ticket_draft(
            title: str,
            description: str,
            category: Literal["hr", "it"],
            priority: Literal[
                "low",
                "medium",
                "high",
                "critical",
            ] = "medium",
        ) -> TicketDraftResponse:

            """
            Prepare a support ticket draft.

            This operation does not create
            a confirmed support ticket.

            Employee confirmation is required
            through the application interface.
            """

            return execute_ticket_operation(
                lambda: draft_service(
                    access_token=access_token,
                    title=title,
                    description=description,
                    category=category,
                    priority=priority,
                )
            )

        @server.tool
        def list_my_tickets() -> dict:

            """
            Retrieve the authenticated employee's
            confirmed support tickets.

            The caller cannot specify employee identity.
            """

            tickets = execute_ticket_operation(
                lambda: list_service(
                    access_token
                )
            )

            return {

                "tickets": [

                    ticket.model_dump(
                        mode="json"
                    )

                    for ticket in tickets
                ]
            }

    elif mode == "approval":

        @server.tool
        def confirm_ticket(
            draft_id: str,
        ) -> TicketResponse:

            """
            Confirm an employee-approved ticket draft.

            Only the trusted application may invoke
            this tool after explicit user confirmation.
            """

            return execute_ticket_operation(
                lambda: confirm_service(
                    access_token=access_token,
                    draft_id=draft_id,
                )
            )

        @server.tool
        def cancel_ticket_draft(
            draft_id: str,
        ) -> TicketDraftResponse:

            """
            Cancel an employee's pending ticket draft.
            """

            return execute_ticket_operation(
                lambda: cancel_service(
                    access_token=access_token,
                    draft_id=draft_id,
                )
            )

    return server

def main() -> None:

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--mode",
        choices=["agent", "approval"],
        default="agent",
    )

    arguments = parser.parse_args()

    access_token = os.environ.pop(
        "HELPDESK_ACCESS_TOKEN",
        None,
    )

    if not access_token:

        raise RuntimeError(
            "Authenticated MCP session required."
        )

    server = create_ticket_mcp_server(
        access_token=access_token,
        mode=arguments.mode,
    )

    server.run(
        transport="stdio"
    )

if __name__ == "__main__":

    main()