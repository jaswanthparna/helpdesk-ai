from datetime import datetime, timezone

from sqlalchemy import update

from ..database.connection import SessionLocal
from ..database.models import AuthSession, Employee
from .authentication import (
    AuthenticatedEmployee,
    authenticate_employee,
)
from .tokens import (
    TokenError,
    create_access_token,
    verify_access_token,
)


# Login and register the session

def login_employee(
    employee_id: str,
    password: str,
) -> str:

    user = authenticate_employee(
        employee_id,
        password,
    )

    if user is None:
        raise TokenError("Invalid employee ID or password.")

    token = create_access_token(user)

    claims = verify_access_token(token)

    expires_at = datetime.fromtimestamp(
        claims["exp"],
        tz=timezone.utc,
    )

    with SessionLocal.begin() as session:

        employee = session.get(
            Employee,
            user.employee_id,
        )

        if employee is None or not employee.is_active:
            raise TokenError("Account unavailable.")

        auth_session = AuthSession(
            jti=claims["jti"],
            employee_id=user.employee_id,
            expires_at=expires_at,
        )

        session.add(auth_session)

    return token


# Verify a token and check its registered session

def validate_session(
    token: str,
) -> AuthenticatedEmployee:

    claims = verify_access_token(token)

    with SessionLocal() as session:

        auth_session = session.get(
            AuthSession,
            claims["jti"],
        )

        if auth_session is None:
            raise TokenError("Session not found.")

        if auth_session.revoked_at is not None:
            raise TokenError("Session has been revoked.")

        if auth_session.expires_at <= datetime.now(timezone.utc):
            raise TokenError("Session has expired.")

        if auth_session.employee_id != claims["sub"]:
            raise TokenError("Invalid session identity.")

        employee = session.get(
            Employee,
            auth_session.employee_id,
        )

        if (
            employee is None
            or not employee.is_active
            or not employee.password_hash
        ):
            raise TokenError("Account unavailable.")

        return AuthenticatedEmployee(
            employee_id=employee.employee_id,
            full_name=employee.full_name,
            department=employee.department.name,
            roles=tuple(
                role.name for role in employee.roles
            ),
        )


# Log out and revoke the current session

def logout_employee(token: str) -> None:

    claims = verify_access_token(token)

    with SessionLocal.begin() as session:

        session.execute(
            update(AuthSession)
            .where(
                AuthSession.jti == claims["jti"],
                AuthSession.employee_id == claims["sub"],
                AuthSession.revoked_at.is_(None),
            )
            .values(
                revoked_at=datetime.now(timezone.utc)
            )
        )