"""Command-line version of HelpDesk AI."""

import os

from getpass import getpass

from dotenv import load_dotenv

from src.helpdesk.agent.runtime import (
    create_helpdesk_runtime,
)

from src.helpdesk.agent.state import TicketPreview

from src.helpdesk.agent.ticket_decision import (
    decide_ticket,
)

from src.helpdesk.security.sessions import (
    login_employee,
    logout_employee,
)


def ask_for_decision(
    access_token: str,
    draft: TicketPreview,
) -> None:

    decision = input(
        "\nType CONFIRM or CANCEL: "
    ).strip().lower()

    if decision not in {"confirm", "cancel"}:

        print("No decision received. The draft will expire.")

        return

    try:

        ticket_id = decide_ticket(
            access_token,
            draft,
            decision,
        )

    except Exception:

        print(
            "The ticket could not be verified. Ask "
            "'show my tickets' before trying again."
        )

        return

    print(
        f"Ticket created: {ticket_id}"
        if ticket_id
        else "Draft cancelled. No ticket was created."
    )


def main() -> None:

    load_dotenv()

    if not os.getenv("GOOGLE_API_KEY"):

        os.environ["GOOGLE_API_KEY"] = getpass(
            "Google Gemini API key: "
        ).strip()

    try:

        access_token = login_employee(
            input("Employee ID: ").strip().upper(),
            getpass("Password: "),
        )

    except Exception:

        print("Login failed.")

        return

    try:

        runtime = create_helpdesk_runtime(access_token)

        print("\nHelpDesk AI. Type exit to quit.")

        while True:

            question = input("\nYou: ").strip()

            if question.lower() == "exit":
                break

            if not question:
                continue

            result = runtime.ask(question)

            response = result.response

            print(f"\nHelpDesk AI: {response.answer}")

            for source in response.sources:
                print(f"  Source: {source}")

            for tool in response.tools_used:
                print(f"  MCP tool: {tool}")

            print(
                f"  [{result.intent} / {response.status} / "
                f"{result.latency_seconds:.1f}s]"
            )

            if response.ticket_draft is not None:

                ask_for_decision(
                    access_token,
                    response.ticket_draft,
                )

    except (KeyboardInterrupt, EOFError):

        print()

    finally:

        logout_employee(access_token)

        print("Signed out.")


if __name__ == "__main__":

    main()
