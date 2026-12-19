from datetime import datetime, timezone

from pydantic import BaseModel
from sqlalchemy import select, and_, literal

from src.helpdesk.database.connection import SessionLocal
from src.helpdesk.database.models import (
    LeaveBalance,
    LeaveType,
)

from src.helpdesk.security.authorization import (
    AuthorizationError,
    authorize_leave_read,
)
from src.helpdesk.security.permissions import PermissionCode
from src.helpdesk.security.tokens import (
    verify_access_token,
)
from src.helpdesk.security.audit import (
    AuditAction,
    AuditReason,
    record_audit_event,
)

from src.helpdesk.services.access import (
    build_access_conditions,
)


class LeaveBalanceItem(BaseModel):

    leave_type: str
    total_days: int
    used_days: int
    remaining_days: int


class LeaveBalanceResponse(BaseModel):

    employee_id: str
    year: int
    balances: list[LeaveBalanceItem]


def get_leave_balances(
    access_token: str,
    target_employee_id: str | None = None,
    year: int | None = None,
) -> LeaveBalanceResponse:

    if year is None:
        year = datetime.now(timezone.utc).year

    if type(year) is not int or not 2000 <= year <= 2100:
        raise ValueError("Invalid leave year.")

    # Initial authorization and audit.
    approved_employee_id = authorize_leave_read(
        access_token,
        target_employee_id,
    )

    # Verify the signed token again.
    claims = verify_access_token(access_token)

    actor_employee_id = claims["sub"]

    # Determine the permissions required by this operation.
    if approved_employee_id == actor_employee_id:

        required_permissions = (
            PermissionCode.LEAVE_READ_SELF.value,
            PermissionCode.LEAVE_READ_ANY.value,
        )

    else:

        required_permissions = (
            PermissionCode.LEAVE_READ_ANY.value,
        )

    conditions = build_access_conditions(
        claims,
        required_permissions,
    )

    # This subquery returns one row only if
    # session and permission checks succeed.
    access_guard = (
        select(literal(True).label("authorized"))
        .where(*conditions)
        .subquery("access_guard")
    )

    with SessionLocal() as db:

        statement = (
            select(
                access_guard.c.authorized,
                LeaveType.name.label("leave_type"),
                LeaveBalance.total_days,
                LeaveBalance.used_days,
            )
            .select_from(access_guard)
            .outerjoin(
                LeaveBalance,
                and_(
                    LeaveBalance.employee_id
                    == approved_employee_id,
                    LeaveBalance.year == year,
                ),
            )
            .outerjoin(
                LeaveType,
                LeaveType.id
                == LeaveBalance.leave_type_id,
            )
            .order_by(LeaveType.name)
        )

        rows = db.execute(statement).all()

    if not rows:

        record_audit_event(
            action=AuditAction.LEAVE_READ,
            reason=AuditReason.ACCESS_CHANGED,
            actor_employee_id=actor_employee_id,
            target_employee_id=approved_employee_id,
        )

        raise AuthorizationError(
            "Access denied: session or permissions "
            "are no longer valid."
        )

    balances = [
        LeaveBalanceItem(
            leave_type=row.leave_type,
            total_days=row.total_days,
            used_days=row.used_days,
            remaining_days=(
                row.total_days - row.used_days
            ),
        )
        for row in rows
        if row.leave_type is not None
    ]

    return LeaveBalanceResponse(
        employee_id=approved_employee_id,
        year=year,
        balances=balances,
    )