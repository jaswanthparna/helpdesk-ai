import hashlib

from datetime import datetime, timedelta, timezone
from uuid import uuid4
from typing import Literal

from pydantic import BaseModel
from sqlalchemy import select

from src.helpdesk.database.connection import SessionLocal

from src.helpdesk.database.models import (
    TicketDraft,
    SupportTicket,
    AuditLog,
)

from src.helpdesk.security.authorization import (
    AuthorizationError,
    get_current_permissions,
)

from src.helpdesk.security.permissions import (
    PermissionCode,
)

from src.helpdesk.security.sessions import (
    validate_session,
)

from src.helpdesk.security.tokens import TokenError

from src.helpdesk.security.guardrails import (
    protect_response,
)

from src.helpdesk.agent.state import AgentResponse


DRAFT_VALIDITY_MINUTES = 15

TicketCategory = Literal["hr", "it"]

TicketPriority = Literal[
    "low",
    "medium",
    "high",
    "critical",
]


class TicketError(Exception):
    """Raised when a ticket operation cannot be completed."""


class TicketDraftResponse(BaseModel):

    draft_id: str
    employee_id: str
    title: str
    description: str
    category: TicketCategory
    priority: TicketPriority
    status: str
    expires_at: datetime


class TicketResponse(BaseModel):

    ticket_id: str
    draft_id: str
    employee_id: str
    title: str
    description: str
    category: TicketCategory
    priority: TicketPriority
    status: str
    created_at: datetime


def utc_now() -> datetime:

    return datetime.now(timezone.utc)


def session_binding(
    access_token: str,
) -> str:

    return hashlib.sha256(
        access_token.encode("utf-8")
    ).hexdigest()


def add_audit_event(
    db,
    *,
    action: str,
    outcome: str,
    reason: str,
    employee_id: str | None,
) -> None:

    db.add(
        AuditLog(
            event_id=str(uuid4()),
            actor_employee_id=employee_id,
            target_employee_id=employee_id,
            action=action,
            outcome=outcome,
            reason=reason,
        )
    )


def record_denied_event(
    *,
    action: str,
    reason: str,
    employee_id: str | None,
) -> None:

    with SessionLocal.begin() as db:

        add_audit_event(
            db,
            action=action,
            outcome="denied",
            reason=reason,
            employee_id=employee_id,
        )


def require_permission(
    access_token: str,
    permission: PermissionCode,
    action: str,
):

    try:

        employee = validate_session(
            access_token
        )

        permissions = get_current_permissions(
            access_token
        )

    except TokenError:

        record_denied_event(
            action=action,
            reason="invalid_session",
            employee_id=None,
        )

        raise

    if permission not in permissions:

        record_denied_event(
            action=action,
            reason="insufficient_permission",
            employee_id=employee.employee_id,
        )

        raise AuthorizationError(
            "You do not have permission "
            "to perform this ticket operation."
        )

    return employee


def validate_ticket_text(
    value: str,
    max_length: int,
) -> str:

    if not isinstance(value, str):

        raise ValueError(
            "Ticket text must be a string."
        )

    value = value.strip()

    if not value:

        raise ValueError(
            "Ticket text cannot be empty."
        )

    if len(value) > max_length:

        raise ValueError(
            f"Ticket text must not exceed "
            f"{max_length} characters."
        )

    protected = protect_response(
        AgentResponse(
            status="supported",
            answer=value,
        )
    )

    if (
        protected.status != "supported"
        or protected.answer != value
    ):

        raise ValueError(
            "Remove sensitive information "
            "from the ticket before submitting."
        )

    return value


def draft_response(
    draft: TicketDraft,
) -> TicketDraftResponse:

    return TicketDraftResponse(
        draft_id=draft.draft_id,
        employee_id=draft.employee_id,
        title=draft.title,
        description=draft.description,
        category=draft.category,
        priority=draft.priority,
        status=draft.status,
        expires_at=draft.expires_at,
    )


def ticket_response(
    ticket: SupportTicket,
    draft: TicketDraft,
) -> TicketResponse:

    return TicketResponse(
        ticket_id=ticket.ticket_id,
        draft_id=draft.draft_id,
        employee_id=draft.employee_id,
        title=draft.title,
        description=draft.description,
        category=draft.category,
        priority=draft.priority,
        status=ticket.status,
        created_at=ticket.created_at,
    )


def create_ticket_draft(
    access_token: str,
    title: str,
    description: str,
    category: TicketCategory,
    priority: TicketPriority = "medium",
) -> TicketDraftResponse:

    employee = require_permission(
        access_token,
        PermissionCode.TICKET_CREATE_SELF,
        "ticket:draft",
    )

    title = validate_ticket_text(
        title,
        max_length=200,
    )

    description = validate_ticket_text(
        description,
        max_length=2000,
    )

    if category not in {"hr", "it"}:

        raise ValueError(
            "Invalid ticket category."
        )

    if priority not in {
        "low",
        "medium",
        "high",
        "critical",
    }:

        raise ValueError(
            "Invalid ticket priority."
        )

    with SessionLocal.begin() as db:

        employee = require_permission(
            access_token,
            PermissionCode.TICKET_CREATE_SELF,
            "ticket:draft",
        )

        draft = TicketDraft(
            draft_id=str(uuid4()),
            employee_id=employee.employee_id,
            session_binding=session_binding(
                access_token
            ),
            title=title,
            description=description,
            category=category,
            priority=priority,
            status="pending",
            expires_at=(
                utc_now()
                + timedelta(
                    minutes=DRAFT_VALIDITY_MINUTES
                )
            ),
        )

        db.add(draft)

        db.flush()

        add_audit_event(
            db,
            action="ticket:draft",
            outcome="allowed",
            reason="draft_created",
            employee_id=employee.employee_id,
        )

        response = draft_response(draft)

    return response


def confirm_ticket_draft(
    access_token: str,
    draft_id: str,
) -> TicketResponse:

    """
    Called only after explicit employee confirmation
    through the trusted application interface.
    """

    employee = require_permission(
        access_token,
        PermissionCode.TICKET_CREATE_SELF,
        "ticket:confirm",
    )

    denial_reason = "invalid_draft"

    try:

        with SessionLocal.begin() as db:

            draft = db.scalar(
                select(TicketDraft)
                .where(
                    TicketDraft.draft_id == draft_id
                )
                .with_for_update()
            )

            if (
                draft is None
                or draft.employee_id
                != employee.employee_id
                or draft.session_binding
                != session_binding(access_token)
            ):

                denial_reason = (
                    "draft_access_denied"
                )

                raise TicketError(
                    "Ticket draft is unavailable."
                )

            require_permission(
                access_token,
                PermissionCode.TICKET_CREATE_SELF,
                "ticket:confirm",
            )

            existing_ticket = db.scalar(
                select(SupportTicket)
                .where(
                    SupportTicket.draft_id
                    == draft.draft_id
                )
            )

            # An already confirmed draft returns
            # the existing ticket instead of
            # creating a duplicate.

            if (
                draft.status == "confirmed"
                and existing_ticket is not None
            ):

                add_audit_event(
                    db,
                    action="ticket:confirm",
                    outcome="allowed",
                    reason="idempotent_replay",
                    employee_id=employee.employee_id,
                )

                return ticket_response(
                    existing_ticket,
                    draft,
                )

            if (
                draft.status != "pending"
                or existing_ticket is not None
            ):

                denial_reason = "invalid_draft_state"

                raise TicketError(
                    "Ticket draft cannot be confirmed."
                )

            if draft.expires_at <= utc_now():

                denial_reason = "draft_expired"

                raise TicketError(
                    "Ticket draft has expired. "
                    "Please create a new draft."
                )

            ticket = SupportTicket(
                ticket_id=str(uuid4()),
                draft_id=draft.draft_id,
                status="open",
            )

            draft.status = "confirmed"
            draft.confirmed_at = utc_now()

            db.add(ticket)

            db.flush()

            add_audit_event(
                db,
                action="ticket:confirm",
                outcome="allowed",
                reason="ticket_created",
                employee_id=employee.employee_id,
            )

            response = ticket_response(
                ticket,
                draft,
            )

        return response

    except TicketError:

        record_denied_event(
            action="ticket:confirm",
            reason=denial_reason,
            employee_id=employee.employee_id,
        )

        raise


def cancel_ticket_draft(
    access_token: str,
    draft_id: str,
) -> TicketDraftResponse:

    employee = require_permission(
        access_token,
        PermissionCode.TICKET_CREATE_SELF,
        "ticket:cancel",
    )

    denial_reason = "invalid_draft"

    try:

        with SessionLocal.begin() as db:

            draft = db.scalar(
                select(TicketDraft)
                .where(
                    TicketDraft.draft_id == draft_id
                )
                .with_for_update()
            )

            if (
                draft is None
                or draft.employee_id
                != employee.employee_id
                or draft.session_binding
                != session_binding(access_token)
            ):

                denial_reason = (
                    "draft_access_denied"
                )

                raise TicketError(
                    "Ticket draft is unavailable."
                )

            require_permission(
                access_token,
                PermissionCode.TICKET_CREATE_SELF,
                "ticket:cancel",
            )

            if draft.status == "confirmed":

                denial_reason = (
                    "already_confirmed"
                )

                raise TicketError(
                    "A confirmed draft cannot "
                    "be cancelled."
                )

            if draft.status == "cancelled":

                reason = "idempotent_replay"

            else:

                draft.status = "cancelled"

                reason = "draft_cancelled"

            add_audit_event(
                db,
                action="ticket:cancel",
                outcome="allowed",
                reason=reason,
                employee_id=employee.employee_id,
            )

            response = draft_response(draft)

        return response

    except TicketError:

        record_denied_event(
            action="ticket:cancel",
            reason=denial_reason,
            employee_id=employee.employee_id,
        )

        raise


def list_my_tickets(
    access_token: str,
) -> list[TicketResponse]:

    employee = require_permission(
        access_token,
        PermissionCode.TICKET_READ_SELF,
        "ticket:read",
    )

    with SessionLocal.begin() as db:

        statement = (
            select(
                SupportTicket,
                TicketDraft,
            )
            .join(
                TicketDraft,
                SupportTicket.draft_id
                == TicketDraft.draft_id,
            )
            .where(
                TicketDraft.employee_id
                == employee.employee_id
            )
            .order_by(
                SupportTicket.created_at.desc()
            )
            .limit(100)
        )

        records = db.execute(
            statement
        ).all()

        require_permission(
            access_token,
            PermissionCode.TICKET_READ_SELF,
            "ticket:read",
        )

        responses = [

            ticket_response(ticket, draft)

            for ticket, draft in records

        ]

        add_audit_event(
            db,
            action="ticket:read",
            outcome="allowed",
            reason="own_records",
            employee_id=employee.employee_id,
        )

    return responses