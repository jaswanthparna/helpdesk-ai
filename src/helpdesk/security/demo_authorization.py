from getpass import getpass

from src.helpdesk.security.authorization import (
    AuthorizationError,
    authorize_leave_read,
    get_current_permissions,
)
from src.helpdesk.security.sessions import (
    login_employee,
    logout_employee,
)
from src.helpdesk.security.tokens import TokenError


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
        print("\nLogin successful!")

        permissions = get_current_permissions(
            access_token
        )

        print("\nCurrent permissions:")

        for permission in sorted(permissions):
            print(f"  - {permission}")

        while True:

            target = input(
                "\nEnter target employee ID "
                "(or exit): "
            ).strip()

            if target.lower() == "exit":
                break

            try:
                approved_id = authorize_leave_read(
                    access_token=access_token,
                    target_employee_id=target,
                )

                print("Authorization successful!")
                print(
                    f"Approved employee: {approved_id}"
                )

            except AuthorizationError as error:
                print(error)

            except TokenError as error:
                print(f"Session invalid: {error}")
                break

    finally:
        logout_employee(access_token)
        print("\nSession logged out.")


if __name__ == "__main__":
    main()