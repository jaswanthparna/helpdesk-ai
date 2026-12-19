from getpass import getpass

from src.helpdesk.security.sessions import (
    login_employee,
    logout_employee,
)
from src.helpdesk.security.authorization import (
    AuthorizationError,
)
from src.helpdesk.security.tokens import TokenError

from src.helpdesk.services.employee_service import (
    get_my_profile,
)
from src.helpdesk.services.leave_service import (
    get_leave_balances,
)


def main() -> None:

    employee_id = input("Employee ID: ").strip()
    password = getpass("Password: ")

    try:
        token = login_employee(
            employee_id,
            password,
        )

    except TokenError as error:
        print(f"Login failed: {error}")
        return

    try:

        print("\nEmployee profile:")

        profile = get_my_profile(token)

        print(
            profile.model_dump_json(indent=2)
        )

        while True:

            target = input(
                "\nTarget employee ID "
                "(Enter for own, exit to quit): "
            ).strip()

            if target.lower() == "exit":
                break

            try:

                result = get_leave_balances(
                    access_token=token,
                    target_employee_id=target or None,
                )

                print(
                    result.model_dump_json(indent=2)
                )

            except AuthorizationError as error:
                print(error)

    except (AuthorizationError, TokenError) as error:
        print(error)

    finally:
        logout_employee(token)
        print("\nSession logged out.")


if __name__ == "__main__":
    main()