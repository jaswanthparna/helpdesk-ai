import re

from enum import StrEnum
from uuid import uuid4

from src.helpdesk.database.connection import SessionLocal
from src.helpdesk.database.models import AuditLog

class AuditAction(StrEnum):
    LEAVE_READ = "leave:read"
    POLICY_READ = "policy:read"
    PROFILE_READ = "profile:read"

class AuditReason(StrEnum):
    OWN_RECORD = "own_record"
    GLOBAL_PERMISSION = "global_permission"
    PERMISSION_GRANTED = "permission_granted"

    INSUFFICIENT_PERMISSION = "insufficient_permission"
    INVALID_SESSION = "invalid_session"
    INVALID_TARGET = "invalid_target"

    ACCESS_CHANGED = "access_changed"

ALLOWED_REASONS = frozenset({
    AuditReason.OWN_RECORD,
    AuditReason.GLOBAL_PERMISSION,
    AuditReason.PERMISSION_GRANTED,
})

EMPLOYEE_ID_PATTERN = re.compile(
    r"(?:E[0-9]{3,12}|T[0-9A-F]{12})"
)

def safe_employee_id(
    employee_id: str | None,
) -> str | None:

    if employee_id is None:
        return None

    employee_id = employee_id.strip().upper()

    if EMPLOYEE_ID_PATTERN.fullmatch(employee_id):
        return employee_id

    return None

def record_audit_event(
    *,
    action: AuditAction,
    reason: AuditReason,
    actor_employee_id: str | None = None,
    target_employee_id: str | None = None,
) -> str:
    """
    Store a structured authorization decision.
    """

    event_id = str(uuid4())

    outcome = (
        "allowed"
        if reason in ALLOWED_REASONS
        else "denied"
    )

    with SessionLocal.begin() as db:

        event = AuditLog(
            event_id=event_id,
            actor_employee_id=safe_employee_id(
                actor_employee_id
            ),
            target_employee_id=safe_employee_id(
                target_employee_id
            ),
            action=action.value,
            outcome=outcome,
            reason=reason.value,
        )

        db.add(event)

    return event_id