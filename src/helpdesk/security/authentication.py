import secrets
from dataclasses import dataclass

from ..database.connection import SessionLocal
from ..database.models import Employee
from .passwords import hash_password, verify_password


# Dummy hash reduces obvious timing differences
# when a username does not exist.

DUMMY_HASH = hash_password(secrets.token_urlsafe(32))


@dataclass(frozen=True)
class AuthenticatedEmployee:

    employee_id: str
    full_name: str
    department: str
    roles: tuple[str, ...]


def authenticate_employee(
    employee_id: str,
    password: str,
) -> AuthenticatedEmployee | None:

    with SessionLocal() as session:

        employee = session.get(
            Employee,
            employee_id.strip().upper(),
        )

        if employee is None:

            verify_password(password, DUMMY_HASH)

            return None

        if not employee.is_active or not employee.password_hash:

            verify_password(password, DUMMY_HASH)

            return None

        if not verify_password(
            password,
            employee.password_hash,
        ):

            return None

        return AuthenticatedEmployee(
            employee_id=employee.employee_id,
            full_name=employee.full_name,
            department=employee.department.name,
            roles=tuple(
                role.name for role in employee.roles
            ),
        )