import os

from getpass import getpass
from time import perf_counter
from uuid import UUID

os.environ["LANGSMITH_TRACING"] = "false"

os.environ["LANGCHAIN_TRACING_V2"] = "false"


from src.helpdesk.agent.graph import (
    build_helpdesk_graph,
)

from src.helpdesk.agent.model import (
    create_chat_model,
)

from src.helpdesk.agent.fast_router import (
    route_request,
)

from src.helpdesk.agent.handlers import (
    create_policy_handler,
    create_employee_handler,
)

from src.helpdesk.agent.mixed import (
    create_mixed_handler,
)

from src.helpdesk.agent.ticket_handler import (
    create_ticket_handler,
)

from src.helpdesk.agent.state import (
    AgentResponse,
)

from src.helpdesk.security.guardrails import (
    screen_question,
)

from src.helpdesk.security.sessions import (
    login_employee,
    logout_employee,
    validate_session,
)

from src.helpdesk.rag.embeddings import (
    GeminiPolicyEmbeddings,
)

from src.helpdesk.rag.rerank_model import (
    create_rerank_model,
)

from src.helpdesk.mcp.ticket_client import (
    submit_ticket_decision,
)


def handle_ticket_confirmation(
    access_token: str,
    employee_id: str,
    response: AgentResponse,
) -> None:

    """
    Handle explicit employee confirmation outside
    the autonomous LangGraph execution workflow.
    """

    if (

        response.status
        != "awaiting_confirmation"

        or response.ticket_draft
        is None
    ):

        return

    draft = response.ticket_draft

    if draft.employee_id != employee_id:

        print(
            "\nTicket ownership validation failed."
        )

        return

    print("\n" + "=" * 60)

    print("EMPLOYEE CONFIRMATION REQUIRED")

    print("=" * 60)

    print(f"Title: {draft.title}")

    print(f"Description: {draft.description}")

    print(f"Category: {draft.category.upper()}")

    print(f"Priority: {draft.priority}")

    print(
        f"Draft expires at: "
        f"{draft.expires_at.isoformat()}"
    )

    print(
        "\nNo confirmed support ticket "
        "has been created yet."
    )

    decision = input(
        "\nEnter CONFIRM or CANCEL: "
    ).strip().lower()

    if decision not in {

        "confirm",

        "cancel",
    }:

        print(
            "\nNo explicit confirmation received."
        )

        print(
            "Draft remains pending until expiry."
        )

        return

    started_at = perf_counter()

    try:

        # Verify that the employee session
        # remains valid before the operation.

        authenticated = validate_session(
            access_token
        )

        if (
            authenticated.employee_id
            != employee_id
        ):

            raise RuntimeError(
                "Employee session mismatch."
            )

        # Execute through the trusted
        # approval-mode MCP server.

        operation = submit_ticket_decision(

            access_token=access_token,

            draft_id=draft.draft_id,

            decision=decision,
        )

        # Recheck authorization before
        # releasing the operation result.

        validate_session(
            access_token
        )

        if (

            operation.get("employee_id")
            != employee_id

            or operation.get("draft_id")
            != draft.draft_id
        ):

            raise RuntimeError(
                "Unexpected ticket response."
            )

        # Ensure the returned ticket details
        # match the reviewed draft.

        for field in (

            "title",

            "description",

            "category",

            "priority",
        ):

            if (

                operation.get(field)

                != getattr(draft, field)
            ):

                raise RuntimeError(
                    "Ticket information mismatch."
                )

        if decision == "confirm":

            if operation.get("status") != "open":

                raise RuntimeError(
                    "Unexpected ticket status."
                )

            ticket_id = str(
                UUID(operation["ticket_id"])
            )

            print("\n" + "=" * 60)

            print("TICKET CREATED SUCCESSFULLY")

            print("=" * 60)

            print(f"Ticket ID: {ticket_id}")

            print(f"Employee: {employee_id}")

            print(f"Title: {draft.title}")

            print(
                f"Category: "
                f"{draft.category.upper()}"
            )

            print(f"Priority: {draft.priority}")

            print("Status: Open")

            print(
                "\nTool executed:"
            )

            print(" - confirm_ticket")

        elif decision == "cancel":

            if (

                operation.get("status")

                != "cancelled"
            ):

                raise RuntimeError(
                    "Unexpected cancellation status."
                )

            print(
                "\nTicket draft cancelled successfully."
            )

            print(
                "No support ticket was created."
            )

            print("\nTool executed:")

            print(" - cancel_ticket_draft")

        elapsed = (
            perf_counter()
            - started_at
        )

        print(
            f"\nDecision execution latency: "
            f"{elapsed:.3f}s"
        )

    except Exception:

        print(
            "\nThe ticket operation could not "
            "be safely verified."
        )

        print(
            "Please check your support tickets "
            "before attempting another request."
        )

    print("-" * 60)


def main() -> None:

    api_key = getpass(
        "Google Gemini API key: "
    ).strip()

    if not api_key:

        print(
            "Google Gemini API key is required."
        )

        return

    os.environ["GOOGLE_API_KEY"] = api_key

    employee_id = input(
        "Employee ID: "
    ).strip().upper()

    password = getpass(
        "Password: "
    )

    # Employee authentication.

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
            "\nInitializing HelpDesk AI..."
        )

        authenticated = validate_session(
            access_token
        )

        # Initialize the Gemini chat model.

        model = create_chat_model()

        # Initialize advanced RAG.

        embeddings = GeminiPolicyEmbeddings(

            api_key=api_key
        )

        rerank_model = create_rerank_model()

        verification_model = create_chat_model()

        # --------------------------------------
        # Handler 1: Policy Agent
        # --------------------------------------

        policy_handler = create_policy_handler(

            access_token=access_token,

            embeddings=embeddings,

            rerank_model=rerank_model,

            generation_model=model,

            verification_model=verification_model,
        )

        # --------------------------------------
        # Handler 2: Employee Agent
        # --------------------------------------

        employee_handler = create_employee_handler(

            access_token=access_token,

            employee_id=(
                authenticated.employee_id
            ),
        )

        # --------------------------------------
        # Handler 3: Combined RAG + MCP Agent
        # --------------------------------------

        mixed_handler = create_mixed_handler(

            policy_handler=policy_handler,

            employee_handler=employee_handler,
        )

        # --------------------------------------
        # Handler 4: Support Ticket Agent
        # --------------------------------------

        ticket_handler = create_ticket_handler(

            access_token=access_token,

            employee_id=(
                authenticated.employee_id
            ),
        )

        # --------------------------------------
        # Build unified LangGraph workflow
        # --------------------------------------

        graph = build_helpdesk_graph(

            authorize=lambda: (

                validate_session(
                    access_token
                )
            ),

            screen_question=screen_question,

            route_question=lambda question: (

                route_request(

                    question,

                    model,
                )
            ),

            policy_handler=policy_handler,

            employee_handler=employee_handler,

            mixed_handler=mixed_handler,

            ticket_handler=ticket_handler,
        )

        print(
            "\nHelpDesk AI — Unified Agent"
        )

        print("=" * 60)

        print("LangGraph: Enabled")

        print("Hybrid intent routing: Enabled")

        print("Secure MCP: Enabled")

        print("Advanced RAG: Enabled")

        print("Combined RAG + MCP: Enabled")

        print("Support ticket workflow: Enabled")

        print("Human confirmation: Enabled")

        print("Ticket idempotency: Enabled")

        print("Local input guardrails: Enabled")

        print("Output protection: Enabled")

        print("Session authorization: Enabled")

        print("=" * 60)

        print(

            f"Authenticated employee: "

            f"{authenticated.employee_id}"
        )

        print("Type exit to quit.")

        # --------------------------------------
        # Conversation loop
        # --------------------------------------

        while True:

            question = input(
                "\nYou: "
            ).strip()

            if question.lower() == "exit":

                break

            if not question:

                continue

            started_at = perf_counter()

            try:

                result = graph.invoke(

                    {
                        "question": question,
                    }
                )

                # Graph finalization already applies
                # authorization and output guardrails.

                response = result["response"]

                print(

                    f"\nIntent: "

                    f"{result.get('intent', 'blocked')}"
                )

                print(
                    f"Status: {response.status}"
                )

                print("\nHelpDesk AI:")

                print(response.answer)

                # Display validated policy citations.

                if response.citations:

                    print("\nCitations:")

                    for citation in (
                        response.citations
                    ):

                        print(
                            f" - {citation}"
                        )

                # Display executed tools.

                if response.tools_used:

                    print("\nTools executed:")

                    for tool in (
                        response.tools_used
                    ):

                        print(
                            f" - {tool}"
                        )

                elapsed = (

                    perf_counter()

                    - started_at
                )

                print(
                    f"\nAgent latency: "
                    f"{elapsed:.3f}s"
                )

                # ----------------------------------
                # Human-in-the-loop confirmation
                # ----------------------------------

                if (

                    response.status
                    == "awaiting_confirmation"

                    and response.ticket_draft
                    is not None
                ):

                    handle_ticket_confirmation(

                        access_token=access_token,

                        employee_id=(
                            authenticated.employee_id
                        ),

                        response=response,
                    )

                print("-" * 60)

            except Exception:

                print(

                    "\nThe request could not "

                    "be completed safely."
                )

    except KeyboardInterrupt:

        print(
            "\nSession interrupted by employee."
        )

    except Exception as exc:

        print(

            "\nAgent initialization failed: "

            f"{type(exc).__name__}"
        )

    finally:

        try:

            logout_employee(
                access_token
            )

            print("\nSession logged out.")

        except Exception:

            print(
                "\nSession logout could not "
                "be verified."
            )


if __name__ == "__main__":

    main()