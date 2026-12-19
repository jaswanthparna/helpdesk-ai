from sqlalchemy import select

from src.helpdesk.database.connection import SessionLocal
from src.helpdesk.database.models import (
    Employee,
    EmployeeRole,
    RolePermission,
)
from src.helpdesk.security.permissions import PermissionCode
from src.helpdesk.security.sessions import validate_session

from src.helpdesk.security.audit import (
    AuditAction,
    AuditReason,
    record_audit_event,
    safe_employee_id,
)

from src.helpdesk.security.tokens import TokenError

class AuthorizationError(Exception):
    """Raised when an employee lacks required access."""

    pass


def _load_employee_permissions(
    employee_id: str,
) -> frozenset[str]:
    """
    Load current permissions directly from PostgreSQL.
    """

    with SessionLocal() as db:

        statement = (
            select(RolePermission.permission_code)
            .select_from(EmployeeRole)
            .join(
                RolePermission,
                EmployeeRole.role_id
                == RolePermission.role_id,
            )
            .join(
                Employee,
                Employee.employee_id
                == EmployeeRole.employee_id,
            )
            .where(
                EmployeeRole.employee_id == employee_id,
                Employee.is_active.is_(True),
            )
            .distinct()
        )

        permissions = db.scalars(statement).all()

        return frozenset(permissions)


def get_current_permissions(
    access_token: str,
) -> frozenset[str]:
    """
    Return permissions for the authenticated employee.
    """

    employee = validate_session(access_token)

    return _load_employee_permissions(
        employee.employee_id
    )


def authorize_policy_read(
    access_token: str,
) -> None:

    try:
        employee = validate_session(access_token)

    except TokenError:

        record_audit_event(
            action=AuditAction.POLICY_READ,
            reason=AuditReason.INVALID_SESSION,
        )

        raise

    permissions = _load_employee_permissions(
        employee.employee_id
    )

    if PermissionCode.POLICY_READ not in permissions:

        record_audit_event(
            action=AuditAction.POLICY_READ,
            reason=AuditReason.INSUFFICIENT_PERMISSION,
            actor_employee_id=employee.employee_id,
        )

        raise AuthorizationError(
            "Access denied: policy access "
            "is not permitted."
        )

    record_audit_event(
        action=AuditAction.POLICY_READ,
        reason=AuditReason.PERMISSION_GRANTED,
        actor_employee_id=employee.employee_id,
    )

def authorize_leave_read(
    access_token: str,
    target_employee_id: str | None = None,
) -> str:

    try:
        employee = validate_session(access_token)

    except TokenError:
        record_audit_event(
            action=AuditAction.LEAVE_READ,
            reason=AuditReason.INVALID_SESSION,
        )

        raise

    permissions = _load_employee_permissions(
        employee.employee_id
    )

    if target_employee_id is None:
        target_employee_id = employee.employee_id

    target_employee_id = safe_employee_id(
        target_employee_id
    )

    if target_employee_id is None:

        record_audit_event(
            action=AuditAction.LEAVE_READ,
            reason=AuditReason.INVALID_TARGET,
            actor_employee_id=employee.employee_id,
        )

        raise AuthorizationError(
            "Access denied: invalid employee ID."
        )

    # HR permission to read employee leave records.
    if PermissionCode.LEAVE_READ_ANY in permissions:

        record_audit_event(
            action=AuditAction.LEAVE_READ,
            reason=AuditReason.GLOBAL_PERMISSION,
            actor_employee_id=employee.employee_id,
            target_employee_id=target_employee_id,
        )

        return target_employee_id

    # Permission to read own leave record.
    if (
        target_employee_id == employee.employee_id
        and PermissionCode.LEAVE_READ_SELF in permissions
    ):

        record_audit_event(
            action=AuditAction.LEAVE_READ,
            reason=AuditReason.OWN_RECORD,
            actor_employee_id=employee.employee_id,
            target_employee_id=target_employee_id,
        )

        return target_employee_id

    # Unauthorized access.
    record_audit_event(
        action=AuditAction.LEAVE_READ,
        reason=AuditReason.INSUFFICIENT_PERMISSION,
        actor_employee_id=employee.employee_id,
        target_employee_id=target_employee_id,
    )

    raise AuthorizationError(
        "Access denied: you are not authorized "
        "to view this leave record."
    )