from getpass import getpass

from sqlalchemy import text

from ..core.config import settings
from ..database.connection import SessionLocal
from ..database.models import Employee
from .passwords import hash_password
from .authentication import authenticate_employee


def setup_demo_password() -> None:

    if not settings.DEMO_MODE:
        raise RuntimeError("Demo mode is disabled.")

    with SessionLocal.begin() as session:

        database = session.scalar(
            text("SELECT current_database()")
        )

        if database not in ("helpdesk", "helpdesk_test"):
            raise RuntimeError("Not a demo database.")

        employee = session.get(Employee, "E102")

        if employee is None:
            raise RuntimeError("E102 was not found.")

        if employee.password_hash is not None:
            print("Demo password already configured.")
            return

        password = getpass(
            "Create demo password (minimum 15 characters): "
        )

        confirm = getpass("Confirm password: ")

        if password != confirm:
            raise ValueError("Passwords do not match.")

        employee.password_hash = hash_password(password)

    print("Demo password configured successfully.")


def login_demo() -> None:

    employee_id = input("Employee ID: ")

    password = getpass("Password: ")

    user = authenticate_employee(
        employee_id,
        password,
    )

    if user is None:

        print("Invalid employee ID or password.")

        return

    print("\nLogin successful!")
    print(f"Employee ID: {user.employee_id}")
    print(f"Name: {user.full_name}")
    print(f"Department: {user.department}")
    print(f"Roles: {', '.join(user.roles)}")


if __name__ == "__main__":

    setup_demo_password()

    print("\n--- Employee Login ---")

    login_demo()