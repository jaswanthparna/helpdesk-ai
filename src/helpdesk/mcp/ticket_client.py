import asyncio

from typing import Literal

from fastmcp import Client

from fastmcp.client.transports import (
    StdioTransport,
)

from src.helpdesk.mcp.client import (
    build_mcp_connection,
)

AGENT_TICKET_TOOLS = frozenset({

    "create_ticket_draft",

    "list_my_tickets",
})

APPROVAL_TICKET_TOOLS = frozenset({

    "confirm_ticket",

    "cancel_ticket_draft",
})

ServerMode = Literal["agent", "approval"]

class TicketMCPError(RuntimeError):

    """Raised when a ticket MCP operation fails."""

def create_ticket_mcp_client(
    access_token: str,
    mode: ServerMode = "agent",
) -> Client:

    if mode not in {"agent", "approval"}:

        raise ValueError(
            "Invalid ticket MCP mode."
        )

    connection = build_mcp_connection(
        access_token
    )

    transport = StdioTransport(

        command=connection["command"],

        args=[

            "-m",

            "src.helpdesk.mcp.ticket_server",

            "--mode",

            mode,
        ],

        cwd=connection["cwd"],

        env=connection["env"],

        keep_alive=False,
    )

    return Client(
        transport
    )

def normalize_tool_result(
    result,
) -> dict:

    if result.is_error:

        raise TicketMCPError(
            "Ticket operation was not completed."
        )

    data = result.structured_content

    if data is None:

        data = result.data

    if hasattr(data, "model_dump"):

        data = data.model_dump(
            mode="json"
        )

    if (
        isinstance(data, dict)
        and set(data) == {"result"}
    ):

        data = data["result"]

    if hasattr(data, "model_dump"):

        data = data.model_dump(
            mode="json"
        )

    if not isinstance(data, dict):

        raise TicketMCPError(
            "Invalid ticket tool response."
        )

    return data

async def _call_ticket_tool(
    access_token: str,
    tool_name: str,
    arguments: dict,
    mode: ServerMode,
) -> dict:

    if mode == "agent":

        allowed_tools = AGENT_TICKET_TOOLS

    elif mode == "approval":

        allowed_tools = APPROVAL_TICKET_TOOLS

    else:

        raise TicketMCPError(
            "Invalid ticket MCP mode."
        )

    if tool_name not in allowed_tools:

        raise TicketMCPError(
            "Ticket tool is not permitted "
            "in this execution mode."
        )

    try:

        async with create_ticket_mcp_client(
            access_token,
            mode,
        ) as client:

            result = await client.call_tool(
                tool_name,
                arguments,
            )

            return normalize_tool_result(
                result
            )

    except TicketMCPError:

        raise

    except Exception:

        raise TicketMCPError(
            "The ticket tool could not "
            "complete the request."
        ) from None

async def discover_ticket_tools(
    access_token: str,
    mode: ServerMode = "agent",
) -> list[str]:

    async with create_ticket_mcp_client(
        access_token,
        mode,
    ) as client:

        tools = await client.list_tools()

        return sorted(

            tool.name

            for tool in tools
        )

def call_ticket_agent_tool(
    access_token: str,
    tool_name: str,
    arguments: dict | None = None,
) -> dict:

    """
    Used by the LangGraph ticket handler.

    Explicitly restricted to creating drafts
    and listing the employee's tickets.
    """

    if tool_name not in AGENT_TICKET_TOOLS:

        raise TicketMCPError(
            "The agent cannot execute this tool."
        )

    return asyncio.run(

        _call_ticket_tool(

            access_token=access_token,

            tool_name=tool_name,

            arguments=arguments or {},

            mode="agent",
        )
    )

def submit_ticket_decision(
    access_token: str,
    draft_id: str,
    decision: Literal["confirm", "cancel"],
) -> dict:

    """
    Used only by the trusted application
    after an explicit user action.

    Never register this function as an LLM tool.
    """

    if decision == "confirm":

        tool_name = "confirm_ticket"

    elif decision == "cancel":

        tool_name = "cancel_ticket_draft"

    else:

        raise ValueError(
            "Invalid ticket decision."
        )

    return asyncio.run(

        _call_ticket_tool(

            access_token=access_token,

            tool_name=tool_name,

            arguments={
                "draft_id": draft_id,
            },

            mode="approval",
        )
    )