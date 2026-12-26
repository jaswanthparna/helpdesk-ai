import asyncio
import json

from getpass import getpass
from time import perf_counter

from src.helpdesk.security.sessions import (
    login_employee,
    logout_employee,
)

from src.helpdesk.mcp.ticket_client import (
    discover_ticket_tools,
    call_ticket_agent_tool,
    submit_ticket_decision,
    TicketMCPError,
)

def show_json(
    data: dict,
) -> None:

    print(

        json.dumps(

            data,

            indent=4,

            default=str,
        )
    )

def main() -> None:

    employee_id = input(
        "Employee ID: "
    ).strip().upper()

    password = getpass(
        "Password: "
    )

    try:

        access_token = login_employee(
            employee_id,
            password,
        )

    except Exception:

        print("Login failed.")

        return

    finally:

        del password

    try:

        print(
            "\nHelpDesk AI — Secure Ticket MCP"
        )

        print("=" * 60)

        print(
            "\nDiscovering agent-accessible tools..."
        )

        agent_tools = asyncio.run(

            discover_ticket_tools(

                access_token,

                mode="agent",
            )
        )

        for tool in agent_tools:

            print(f" - {tool}")

        print(
            "\nDiscovering trusted approval tools..."
        )

        approval_tools = asyncio.run(

            discover_ticket_tools(

                access_token,

                mode="approval",
            )
        )

        for tool in approval_tools:

            print(f" - {tool}")

        assert set(agent_tools) == {

            "create_ticket_draft",

            "list_my_tickets",
        }

        assert set(approval_tools) == {

            "confirm_ticket",

            "cancel_ticket_draft",
        }

        assert not (
            set(agent_tools)
            & set(approval_tools)
        )

        print(
            "\nTool isolation verified!"
        )

        started_at = perf_counter()

        draft = call_ticket_agent_tool(

            access_token=access_token,

            tool_name="create_ticket_draft",

            arguments={

                "title": "Broken laptop screen",

                "description": (
                    "The company laptop screen "
                    "is damaged and requires repair."
                ),

                "category": "it",

                "priority": "medium",
            },
        )

        print("\nProposed ticket:")

        show_json(draft)

        if draft.get("status") != "pending":

            raise TicketMCPError(
                "Unexpected draft status."
            )

        draft_id = draft["draft_id"]

        print(
            f"\nDraft creation latency: "
            f"{perf_counter() - started_at:.3f}s"
        )

        print(
            "\nTesting unauthorized agent confirmation..."
        )

        try:

            call_ticket_agent_tool(

                access_token=access_token,

                tool_name="confirm_ticket",

                arguments={

                    "draft_id": draft_id,
                },
            )

        except TicketMCPError:

            print(
                "Correctly blocked: "
                "agent cannot confirm tickets."
            )

        else:

            raise RuntimeError(
                "Agent confirmation was "
                "unexpectedly permitted."
            )

        print(
            "\nEmployee confirmation required."
        )

        decision = input(
            "Enter CONFIRM or CANCEL: "
        ).strip().lower()

        if decision not in {
            "confirm",
            "cancel",
        }:

            print(
                "No explicit decision received."
            )

            return

        started_at = perf_counter()

        result = submit_ticket_decision(

            access_token=access_token,

            draft_id=draft_id,

            decision=decision,
        )

        print("\nOperation result:")

        show_json(result)

        print(
            f"\nDecision execution latency: "
            f"{perf_counter() - started_at:.3f}s"
        )

        if decision == "confirm":

            print(
                "\nTesting idempotent confirmation "
                "through real MCP..."
            )

            repeated = submit_ticket_decision(

                access_token=access_token,

                draft_id=draft_id,

                decision="confirm",
            )

            assert (

                result["ticket_id"]

                == repeated["ticket_id"]
            )

            print(
                "MCP idempotency test passed!"
            )

        print("\nRetrieving my support tickets...")

        tickets = call_ticket_agent_tool(

            access_token=access_token,

            tool_name="list_my_tickets",
        )

        show_json(tickets)

        print(
            "\nSecure MCP ticket demo completed!"
        )

    except Exception as exc:

        print(
            "\nOperation failed: "
            f"{type(exc).__name__}"
        )

    finally:

        logout_employee(
            access_token
        )

        print("\nSession logged out.")

if __name__ == "__main__":

    main()