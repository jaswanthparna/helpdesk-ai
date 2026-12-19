from getpass import getpass

from sqlalchemy import update, func

from src.helpdesk.database.connection import SessionLocal
from src.helpdesk.database.models import Employee, AuthSession
from src.helpdesk.security.passwords import hash_password


def main() -> None:

    employee_id = input(
        "Employee ID: "
    ).strip().upper()

    password = getpass("New password: ")
    confirm_password = getpass("Confirm password: ")

    if password != confirm_password:
        print("Passwords do not match.")
        return

    if len(password) < 12:
        print("Password must contain at least 12 characters.")
        return

    with SessionLocal.begin() as db:

        employee = db.get(Employee, employee_id)

        if employee is None:
            print("Employee not found.")
            return

        employee.password_hash = hash_password(password)

        # Revoke existing sessions for this employee.
        db.execute(
            update(AuthSession)
            .where(
                AuthSession.employee_id == employee_id,
                AuthSession.revoked_at.is_(None),
            )
            .values(revoked_at=func.now())
        )

    print(f"Password updated successfully for {employee_id}.")
    print("Previous sessions revoked.")


if __name__ == "__main__":
    main()