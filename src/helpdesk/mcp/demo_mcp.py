import asyncio
import json

from getpass import getpass

from fastmcp.exceptions import ToolError

from src.helpdesk.security.sessions import (
    login_employee,
    logout_employee,
)
from src.helpdesk.security.tokens import TokenError

from src.helpdesk.mcp.client import (
    create_mcp_client,
)

async def run_mcp_demo(
    access_token: str,
) -> None:

    client = create_mcp_client(access_token)

    async with client:

        print("\nConnected to HelpDesk MCP server.")

        await client.ping()

        print("MCP health check successful.")

        # Discover registered tools.
        tools = await client.list_tools()

        print("\nAvailable MCP tools:")

        for tool in tools:
            print(f"  - {tool.name}")

        # Retrieve authenticated employee profile.
        print("\nCalling get_my_profile...")

        profile_result = await client.call_tool(
            "get_my_profile",
            {},
        )

        print(
            json.dumps(
                profile_result.structured_content,
                indent=2,
            )
        )

        # Retrieve own leave balance.
        print("\nCalling get_my_leave_balance...")

        leave_result = await client.call_tool(
            "get_my_leave_balance",
            {"year": 2026},
        )

        print(
            json.dumps(
                leave_result.structured_content,
                indent=2,
            )
        )

        # Test cross-employee authorization.
        target = input(
            "\nEnter another employee ID to test: "
        ).strip().upper()

        if not target:
            return

        try:

            result = await client.call_tool(
                "get_employee_leave_balance",
                {
                    "employee_id": target,
                    "year": 2026,
                },
            )

            print(
                json.dumps(
                    result.structured_content,
                    indent=2,
                )
            )

        except ToolError as error:

            print(f"MCP tool denied: {error}")

def main() -> None:

    employee_id = input(
        "Employee ID: "
    ).strip().upper()

    password = getpass("Password: ")

    try:
        access_token = login_employee(
            employee_id,
            password,
        )

    except TokenError as error:
        print(f"Login failed: {error}")
        return

    try:
        asyncio.run(
            run_mcp_demo(access_token)
        )

    finally:
        logout_employee(access_token)

        print(
            "\nSession logged out."
        )

if __name__ == "__main__":
    main()