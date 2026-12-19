from getpass import getpass

from .sessions import (
    login_employee,
    validate_session,
    logout_employee,
)
from .tokens import TokenError


def main() -> None:

    employee_id = input("Employee ID: ")
    password = getpass("Password: ")

    try:

        token = login_employee(
            employee_id,
            password,
        )

        print("\nLogin successful.")
        print("Session registered in PostgreSQL.")

        user = validate_session(token)

        print("\nSession validation successful.")
        print(f"Employee: {user.employee_id}")
        print(f"Name: {user.full_name}")
        print(f"Roles: {', '.join(user.roles)}")

        logout_employee(token)

        print("\nLogout successful.")
        print("Session revoked.")

        try:
            validate_session(token)

        except TokenError as error:

            print(f"Access denied: {error}")
            print("Session revocation test passed!")

        else:
            raise AssertionError(
                "Revoked session was incorrectly accepted!"
            )

    except TokenError as error:

        print(f"Authentication failed: {error}")


if __name__ == "__main__":
    main()