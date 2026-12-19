from datetime import datetime, timezone

from sqlalchemy import select, func

from src.helpdesk.database.models import (
    AuthSession,
    Employee,
    EmployeeRole,
    RolePermission,
)


def build_access_conditions(
    claims: dict,
    required_permissions: tuple[str, ...],
):
    """
    Build database-level session and permission checks.

    Claims must come from verify_access_token().
    """

    employee_id = claims["sub"]

    token_expiry = datetime.fromtimestamp(
        claims["exp"],
        tz=timezone.utc,
    )

    active_session = (
        select(AuthSession.jti)
        .select_from(AuthSession)
        .join(
            Employee,
            Employee.employee_id
            == AuthSession.employee_id,
        )
        .where(
            AuthSession.jti == claims["jti"],
            AuthSession.employee_id == employee_id,
            AuthSession.revoked_at.is_(None),
            AuthSession.expires_at
            > func.statement_timestamp(),
            func.statement_timestamp() < token_expiry,
            Employee.is_active.is_(True),
            Employee.password_hash.is_not(None),
            Employee.password_hash != "",
        )
        .correlate(None)
        .exists()
    )

    required_permission = (
        select(EmployeeRole.employee_id)
        .select_from(EmployeeRole)
        .join(
            RolePermission,
            RolePermission.role_id
            == EmployeeRole.role_id,
        )
        .where(
            EmployeeRole.employee_id == employee_id,
            RolePermission.permission_code.in_(
                required_permissions
            ),
        )
        .correlate(None)
        .exists()
    )

    return active_session, required_permission