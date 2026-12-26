from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest

from sqlalchemy import (
    select,
    delete,
    func,
    text,
)

from src.helpdesk.database.connection import (
    SessionLocal,
)

from src.helpdesk.database.models import (
    TicketDraft,
    SupportTicket,
    AuditLog,
)

from src.helpdesk.security.authorization import (
    AuthorizationError,
)

from src.helpdesk.security.permissions import (
    PermissionCode,
)

from src.helpdesk.security.tokens import TokenError

from src.helpdesk.services import ticket_service

from src.helpdesk.services.ticket_service import (
    TicketError,
    create_ticket_draft,
    confirm_ticket_draft,
    cancel_ticket_draft,
    list_my_tickets,
    utc_now,
)


@pytest.fixture
def ticket_env(monkeypatch):

    """
    Use real PostgreSQL transactions with controlled
    authentication and permission test doubles.
    """

    # Safety check: never run these tests
    # against the application database.

    with SessionLocal() as db:

        database_name = db.execute(
            text("SELECT current_database()")
        ).scalar_one()

    if database_name != "helpdesk_test":

        pytest.fail(
            "Ticket tests must run against "
            "the helpdesk_test database."
        )

    employee_token = f"test-{uuid4()}"

    other_employee_token = f"test-{uuid4()}"

    second_session_token = f"test-{uuid4()}"

    identities = {

        employee_token: "E102",

        other_employee_token: "E101",

        second_session_token: "E102",
    }

    permissions = {

        token: {
            PermissionCode.TICKET_CREATE_SELF,
            PermissionCode.TICKET_READ_SELF,
        }

        for token in identities
    }

    revoked_tokens = set()

    def fake_validate_session(token):

        if (
            token not in identities
            or token in revoked_tokens
        ):

            raise TokenError(
                "Invalid or revoked session."
            )

        return SimpleNamespace(
            employee_id=identities[token]
        )

    def fake_get_permissions(token):

        fake_validate_session(token)

        return frozenset(
            permissions[token]
        )

    monkeypatch.setattr(
        ticket_service,
        "validate_session",
        fake_validate_session,
    )

    monkeypatch.setattr(
        ticket_service,
        "get_current_permissions",
        fake_get_permissions,
    )

    created_draft_ids = []

    def make_draft(
        token=employee_token,
        **overrides,
    ):

        payload = {

            "title": "Automated ticket test",

            "description": (
                "Company laptop hardware "
                "requires inspection."
            ),

            "category": "it",

            "priority": "medium",
        }

        payload.update(overrides)

        draft = create_ticket_draft(
            access_token=token,
            **payload,
        )

        created_draft_ids.append(
            draft.draft_id
        )

        return draft

    try:

        yield SimpleNamespace(

            token=employee_token,

            other_token=other_employee_token,

            second_token=second_session_token,

            permissions=permissions,

            revoked_tokens=revoked_tokens,

            make_draft=make_draft,
        )

    finally:

        # Remove only records created by this test.
        # Never perform an unrestricted DELETE.

        if created_draft_ids:

            with SessionLocal.begin() as db:

                db.execute(
                    delete(SupportTicket)
                    .where(
                        SupportTicket.draft_id.in_(
                            created_draft_ids
                        )
                    )
                )

                db.execute(
                    delete(TicketDraft)
                    .where(
                        TicketDraft.draft_id.in_(
                            created_draft_ids
                        )
                    )
                )


def count_tickets(
    draft_id: str,
) -> int:

    with SessionLocal() as db:

        return db.scalar(
            select(func.count())
            .select_from(SupportTicket)
            .where(
                SupportTicket.draft_id
                == draft_id
            )
        )


def get_draft_status(
    draft_id: str,
) -> str:

    with SessionLocal() as db:

        return db.scalar(
            select(TicketDraft.status)
            .where(
                TicketDraft.draft_id
                == draft_id
            )
        )


def test_draft_does_not_create_ticket(ticket_env):

    draft = ticket_env.make_draft()

    assert draft.status == "pending"

    assert draft.employee_id == "E102"

    assert count_tickets(
        draft.draft_id
    ) == 0


def test_confirm_creates_ticket(ticket_env):

    draft = ticket_env.make_draft()

    ticket = confirm_ticket_draft(
        ticket_env.token,
        draft.draft_id,
    )

    assert ticket.status == "open"

    assert ticket.employee_id == "E102"

    assert ticket.draft_id == draft.draft_id

    assert count_tickets(
        draft.draft_id
    ) == 1

    assert get_draft_status(
        draft.draft_id
    ) == "confirmed"


def test_duplicate_confirmation(ticket_env):

    draft = ticket_env.make_draft()

    first = confirm_ticket_draft(
        ticket_env.token,
        draft.draft_id,
    )

    second = confirm_ticket_draft(
        ticket_env.token,
        draft.draft_id,
    )

    assert first.ticket_id == second.ticket_id

    assert count_tickets(
        draft.draft_id
    ) == 1


def test_concurrent_confirmation(ticket_env):

    draft = ticket_env.make_draft()

    def confirm():

        return confirm_ticket_draft(
            ticket_env.token,
            draft.draft_id,
        )

    with ThreadPoolExecutor(
        max_workers=2
    ) as executor:

        first = executor.submit(confirm)

        second = executor.submit(confirm)

        result_one = first.result(timeout=30)

        result_two = second.result(timeout=30)

    assert (
        result_one.ticket_id
        == result_two.ticket_id
    )

    assert count_tickets(
        draft.draft_id
    ) == 1


def test_cancel_does_not_create_ticket(ticket_env):

    draft = ticket_env.make_draft()

    cancelled = cancel_ticket_draft(
        ticket_env.token,
        draft.draft_id,
    )

    assert cancelled.status == "cancelled"

    assert count_tickets(
        draft.draft_id
    ) == 0


def test_cancelled_draft_cannot_be_confirmed(
    ticket_env,
):

    draft = ticket_env.make_draft()

    cancel_ticket_draft(
        ticket_env.token,
        draft.draft_id,
    )

    with pytest.raises(TicketError):

        confirm_ticket_draft(
            ticket_env.token,
            draft.draft_id,
        )

    assert count_tickets(
        draft.draft_id
    ) == 0


def test_confirmed_draft_cannot_be_cancelled(
    ticket_env,
):

    draft = ticket_env.make_draft()

    confirm_ticket_draft(
        ticket_env.token,
        draft.draft_id,
    )

    with pytest.raises(TicketError):

        cancel_ticket_draft(
            ticket_env.token,
            draft.draft_id,
        )

    assert get_draft_status(
        draft.draft_id
    ) == "confirmed"


def test_cross_employee_confirmation_denied(
    ticket_env,
):

    draft = ticket_env.make_draft()

    with pytest.raises(TicketError):

        confirm_ticket_draft(
            ticket_env.other_token,
            draft.draft_id,
        )

    assert count_tickets(
        draft.draft_id
    ) == 0


def test_cross_employee_cancellation_denied(
    ticket_env,
):

    draft = ticket_env.make_draft()

    with pytest.raises(TicketError):

        cancel_ticket_draft(
            ticket_env.other_token,
            draft.draft_id,
        )

    assert get_draft_status(
        draft.draft_id
    ) == "pending"


def test_different_session_cannot_confirm_draft(
    ticket_env,
):

    draft = ticket_env.make_draft()

    # Same employee ID, different session.

    with pytest.raises(TicketError):

        confirm_ticket_draft(
            ticket_env.second_token,
            draft.draft_id,
        )

    assert count_tickets(
        draft.draft_id
    ) == 0


def test_expired_draft_rejected(ticket_env):

    draft = ticket_env.make_draft()

    with SessionLocal.begin() as db:

        record = db.get(
            TicketDraft,
            draft.draft_id,
        )

        record.created_at = (
            utc_now() - timedelta(hours=2)
        )

        record.expires_at = (
            utc_now() - timedelta(hours=1)
        )

    with pytest.raises(TicketError):

        confirm_ticket_draft(
            ticket_env.token,
            draft.draft_id,
        )

    assert count_tickets(
        draft.draft_id
    ) == 0


def test_revoked_session_rejected(ticket_env):

    draft = ticket_env.make_draft()

    ticket_env.revoked_tokens.add(
        ticket_env.token
    )

    with pytest.raises(TokenError):

        confirm_ticket_draft(
            ticket_env.token,
            draft.draft_id,
        )

    assert count_tickets(
        draft.draft_id
    ) == 0


def test_removed_permission_blocks_confirmation(
    ticket_env,
):

    draft = ticket_env.make_draft()

    ticket_env.permissions[
        ticket_env.token
    ].remove(
        PermissionCode.TICKET_CREATE_SELF
    )

    with pytest.raises(AuthorizationError):

        confirm_ticket_draft(
            ticket_env.token,
            draft.draft_id,
        )

    assert count_tickets(
        draft.draft_id
    ) == 0


def test_unauthorized_draft_creation(ticket_env):

    ticket_env.permissions[
        ticket_env.token
    ].remove(
        PermissionCode.TICKET_CREATE_SELF
    )

    with pytest.raises(AuthorizationError):

        ticket_env.make_draft()


def test_ticket_listing_isolation(ticket_env):

    draft_one = ticket_env.make_draft(
        token=ticket_env.token,
    )

    draft_two = ticket_env.make_draft(
        token=ticket_env.other_token,
    )

    first = confirm_ticket_draft(
        ticket_env.token,
        draft_one.draft_id,
    )

    second = confirm_ticket_draft(
        ticket_env.other_token,
        draft_two.draft_id,
    )

    records = list_my_tickets(
        ticket_env.token
    )

    returned_ids = {
        ticket.ticket_id
        for ticket in records
    }

    assert first.ticket_id in returned_ids

    assert second.ticket_id not in returned_ids

    assert all(
        ticket.employee_id == "E102"
        for ticket in records
    )


def test_ticket_read_permission_required(
    ticket_env,
):

    ticket_env.permissions[
        ticket_env.token
    ].remove(
        PermissionCode.TICKET_READ_SELF
    )

    with pytest.raises(AuthorizationError):

        list_my_tickets(
            ticket_env.token
        )


@pytest.mark.parametrize(
    "overrides",
    [

        {"title": ""},

        {"description": " "},

        {"title": "A" * 201},

        {"description": "A" * 2001},

        {"category": "finance"},

        {"priority": "unknown"},
    ],
)
def test_invalid_ticket_fields(
    ticket_env,
    overrides,
):

    with pytest.raises(ValueError):

        ticket_env.make_draft(
            **overrides
        )


def test_sensitive_information_rejected(
    ticket_env,
):

    with pytest.raises(ValueError):

        ticket_env.make_draft(
            description=(
                "Contact me at "
                "employee@example.com"
            ),
        )


def test_session_token_not_stored(ticket_env):

    draft = ticket_env.make_draft()

    with SessionLocal() as db:

        record = db.get(
            TicketDraft,
            draft.draft_id,
        )

        assert (
            record.session_binding
            != ticket_env.token
        )

        assert len(
            record.session_binding
        ) == 64

        assert (
            record.session_binding
            == ticket_service.session_binding(
                ticket_env.token
            )
        )


def test_ticket_confirmation_audited(ticket_env):

    draft = ticket_env.make_draft()

    with SessionLocal() as db:

        previous_id = db.scalar(
            select(
                func.coalesce(
                    func.max(AuditLog.id),
                    0,
                )
            )
        )

    confirm_ticket_draft(
        ticket_env.token,
        draft.draft_id,
    )

    with SessionLocal() as db:

        event = db.scalar(
            select(AuditLog)
            .where(
                AuditLog.id > previous_id,

                AuditLog.actor_employee_id
                == "E102",

                AuditLog.action
                == "ticket:confirm",

                AuditLog.outcome
                == "allowed",

                AuditLog.reason
                == "ticket_created",
            )
            .limit(1)
        )

        assert event is not None


def test_audit_failure_rolls_back_ticket(
    ticket_env,
    monkeypatch,
):

    draft = ticket_env.make_draft()

    def fail_audit(*args, **kwargs):

        raise RuntimeError(
            "Simulated audit failure"
        )

    monkeypatch.setattr(
        ticket_service,
        "add_audit_event",
        fail_audit,
    )

    with pytest.raises(RuntimeError):

        confirm_ticket_draft(
            ticket_env.token,
            draft.draft_id,
        )

    # Neither the ticket nor the confirmation
    # status should have been committed.

    assert count_tickets(
        draft.draft_id
    ) == 0

    assert get_draft_status(
        draft.draft_id
    ) == "pending"
    