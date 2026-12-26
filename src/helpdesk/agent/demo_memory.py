import os

from getpass import getpass

os.environ["LANGSMITH_TRACING"] = "false"

os.environ["LANGCHAIN_TRACING_V2"] = "false"

from src.helpdesk.agent.runtime import (
    create_helpdesk_runtime,
)

from src.helpdesk.security.sessions import (
    login_employee,
    logout_employee,
)


def main() -> None:

    api_key = getpass(
        "Google Gemini API key: "
    ).strip()

    os.environ["GOOGLE_API_KEY"] = api_key

    employee_id = input(
        "Employee ID: "
    ).strip().upper()

    password = getpass(
        "Password: "
    )

    try:

        token = login_employee(

            employee_id,

            password,
        )

    except Exception:

        print("Login failed.")

        return

    finally:

        del password

    runtime = None

    try:

        runtime = create_helpdesk_runtime(
            token
        )

        print(

            "\nHelpDesk AI — Conversational Memory"
        )

        print("=" * 60)

        print("Session-isolated memory: Enabled")

        print("Contextual follow-up resolution: Enabled")

        print("Fresh authorized MCP lookups: Enabled")

        print("Type clear to reset memory.")

        print("Type exit to quit.")

        while True:

            question = input(

                "\nYou: "

            ).strip()

            if question.lower() == "exit":

                break

            if question.lower() == "clear":

                runtime.clear_memory()

                print("Conversation context cleared.")

                continue

            if not question:

                continue

            result = runtime.ask(question)

            if result.context_used:

                print(

                    "\nContext resolved: "

                    f"{result.resolved_question}"
                )

            print(
                f"\nIntent: {result.intent}"
            )

            print(

                f"Status: "

                f"{result.response.status}"
            )

            print("\nHelpDesk AI:")

            print(result.response.answer)

            if result.response.citations:

                print("\nCitations:")

                for citation in result.response.citations:

                    print(f" - {citation}")

            if result.response.tools_used:

                print("\nTools executed:")

                for tool in result.response.tools_used:

                    print(f" - {tool}")

            print(

                f"\nLatency: "

                f"{result.latency_seconds:.3f}s"
            )

            print("-" * 60)

    except KeyboardInterrupt:

        print("\nSession interrupted.")

    except Exception:

        print("\nUnable to initialize the agent.")

    finally:

        if runtime is not None:

            runtime.clear_memory()

        logout_employee(token)

        print("\nSession logged out.")


if __name__ == "__main__":

    main()