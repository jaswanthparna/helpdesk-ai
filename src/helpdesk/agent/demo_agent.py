import asyncio
import os

from getpass import getpass

from src.helpdesk.agent.mcp_agent import (
    ask_agent,
)

from src.helpdesk.security.sessions import (
    login_employee,
    logout_employee,
)

from src.helpdesk.security.tokens import TokenError


async def chat_loop(
    access_token: str,
) -> None:

    print("\nHelpDesk AI is ready.")
    print("Type exit to quit.\n")

    while True:

        question = input("You: ").strip()

        if question.lower() == "exit":
            break

        if not question:
            continue

        try:

            result = await ask_agent(
                access_token,
                question,
            )

            print(
                f"\nHelpDesk AI: {result.answer}"
            )

            if result.tools_used:

                print("\nTools executed:")

                for tool_name in result.tools_used:
                    print(f"  - {tool_name}")

            print()

        except Exception as error:

            print(
                f"Request failed: "
                f"{type(error).__name__}"
            )


def main() -> None:

    # Keep external tracing disabled during this demo.
    os.environ["LANGSMITH_TRACING"] = "false"
    os.environ["LANGCHAIN_TRACING_V2"] = "false"

    if not os.getenv("GOOGLE_API_KEY"):

        os.environ["GOOGLE_API_KEY"] = getpass(
            "Google Gemini API key: "
        )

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
            chat_loop(access_token)
        )

    finally:

        logout_employee(access_token)

        print("\nSession logged out.")


if __name__ == "__main__":
    main()