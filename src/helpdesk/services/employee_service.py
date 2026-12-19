from pydantic import BaseModel
from sqlalchemy import select

from src.helpdesk.database.connection import SessionLocal
from src.helpdesk.database.models import (
    Employee,
    Department,
)

from src.helpdesk.security.permissions import PermissionCode
from src.helpdesk.security.tokens import (
    TokenError,
    verify_access_token,
)
from src.helpdesk.security.authorization import (
    AuthorizationError,
)
from src.helpdesk.security.audit import (
    AuditAction,
    AuditReason,
    record_audit_event,
)

from src.helpdesk.services.access import (
    build_access_conditions,
)


class EmployeeProfile(BaseModel):

    employee_id: str
    full_name: str
    department: str


def get_my_profile(
    access_token: str,
) -> EmployeeProfile:

    try:
        claims = verify_access_token(access_token)

    except TokenError:

        record_audit_event(
            action=AuditAction.PROFILE_READ,
            reason=AuditReason.INVALID_SESSION,
        )

        raise

    employee_id = claims["sub"]

    conditions = build_access_conditions(
        claims,
        (PermissionCode.PROFILE_READ_SELF.value,),
    )

    with SessionLocal() as db:

        statement = (
            select(
                Employee.employee_id,
                Employee.full_name,
                Department.name.label("department"),
            )
            .join(
                Department,
                Employee.department_id
                == Department.id,
            )
            .where(
                Employee.employee_id == employee_id,
                *conditions,
            )
        )

        row = db.execute(statement).one_or_none()

    if row is None:

        record_audit_event(
            action=AuditAction.PROFILE_READ,
            reason=AuditReason.ACCESS_CHANGED,
            actor_employee_id=employee_id,
        )

        raise AuthorizationError(
            "Access denied: profile unavailable."
        )

    record_audit_event(
        action=AuditAction.PROFILE_READ,
        reason=AuditReason.OWN_RECORD,
        actor_employee_id=employee_id,
        target_employee_id=employee_id,
    )

    return EmployeeProfile(
        employee_id=row.employee_id,
        full_name=row.full_name,
        department=row.department,
    )