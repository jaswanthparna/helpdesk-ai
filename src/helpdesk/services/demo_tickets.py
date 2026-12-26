from getpass import getpass

from src.helpdesk.security.sessions import (
    login_employee,
    logout_employee,
)

from src.helpdesk.services.ticket_service import (
    create_ticket_draft,
    confirm_ticket_draft,
    cancel_ticket_draft,
    list_my_tickets,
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

        print("\nLogin successful!")

        print(
            "\nHelpDesk AI — Support Ticket System"
        )

        print("=" * 60)

        draft = create_ticket_draft(
            access_token=access_token,
            title="Broken laptop screen",
            description=(
                "My company laptop screen is "
                "damaged and requires inspection."
            ),
            category="it",
            priority="medium",
        )

        print("\nProposed support ticket:")

        print(
            draft.model_dump_json(indent=4)
        )

        print(
            "\nNo support ticket has been created yet."
        )

        decision = input(
            "\nEnter CONFIRM or CANCEL: "
        ).strip().upper()

        if decision == "CONFIRM":

            ticket = confirm_ticket_draft(
                access_token=access_token,
                draft_id=draft.draft_id,
            )

            print(
                "\nTicket created successfully!"
            )

            print(
                ticket.model_dump_json(indent=4)
            )

            print(
                "\nTesting duplicate confirmation..."
            )

            duplicate = confirm_ticket_draft(
                access_token=access_token,
                draft_id=draft.draft_id,
            )

            assert (
                duplicate.ticket_id
                == ticket.ticket_id
            )

            print(
                "Idempotency test passed!"
            )

            print(
                "Duplicate ticket prevented."
            )

        elif decision == "CANCEL":

            cancelled = cancel_ticket_draft(
                access_token=access_token,
                draft_id=draft.draft_id,
            )

            print(
                f"\nDraft status: "
                f"{cancelled.status}"
            )

            print(
                "No support ticket created."
            )

        else:

            print(
                "\nNo confirmation received."
            )

            print(
                "Draft remains pending until expiry."
            )

        print("\nMy support tickets:")

        tickets = list_my_tickets(
            access_token
        )

        for ticket in tickets:

            print(
                ticket.model_dump_json(indent=4)
            )

        print(
            f"\nTotal tickets: {len(tickets)}"
        )

    except Exception as exc:

        print(
            "\nTicket operation failed: "
            f"{type(exc).__name__}"
        )

    finally:

        logout_employee(
            access_token
        )

        print(
            "\nSession logged out."
        )


if __name__ == "__main__":

    main()