from uuid import uuid4

import pytest
from sqlalchemy import delete, select, func

from src.helpdesk.database.connection import SessionLocal
from src.helpdesk.database.models import (
    Employee,
    Department,
    Role,
    EmployeeRole,
    AuthSession,
    LeaveBalance,
    LeaveType,
)

from src.helpdesk.security.passwords import hash_password

from src.helpdesk.security.authorization import (
    AuthorizationError,
    authorize_leave_read,
    authorize_policy_read,
)

from src.helpdesk.security.sessions import (
    login_employee,
    logout_employee,
)

from src.helpdesk.security.tokens import TokenError

from src.helpdesk.database.models import AuditLog

from src.helpdesk.services.employee_service import (
    get_my_profile,
)

from src.helpdesk.services import leave_service

import asyncio

from fastmcp import Client

from src.helpdesk.mcp.server import (
    create_mcp_server,
)

from src.helpdesk.mcp.client import (
    create_mcp_client,
)

TEST_PASSWORD = "Fictional-RBAC-Test-2026!"


@pytest.fixture(scope="module", autouse=True)
def verify_test_database():
    """
    Prevent integration tests from modifying
    the main application database.
    """

    with SessionLocal() as db:
        database_name = db.scalar(
            select(func.current_database())
        )

    if database_name != "helpdesk_test":
        pytest.fail(
            "Authorization tests must run against "
            "the helpdesk_test database."
        )


@pytest.fixture
def employee_factory():
    """
    Create isolated test employees with selected roles.
    Remove their records after each test.
    """

    created_employees = []

    def create_employee(role_name: str):

        employee_id = (
            f"T{uuid4().hex[:12]}".upper()
        )

        with SessionLocal.begin() as db:

            department_id = db.scalar(
                select(Department.id).limit(1)
            )

            role_id = db.scalar(
                select(Role.id).where(
                    Role.name == role_name
                )
            )

            if department_id is None:
                raise RuntimeError(
                    "Test department not found."
                )

            if role_id is None:
                raise RuntimeError(
                    f"Test role not found: {role_name}"
                )

            employee = Employee(
                employee_id=employee_id,
                full_name="RBAC Test Employee",
                department_id=department_id,
                password_hash=hash_password(
                    TEST_PASSWORD
                ),
                is_active=True,
            )

            db.add(employee)
            db.flush()

            db.add(
                EmployeeRole(
                    employee_id=employee_id,
                    role_id=role_id,
                )
            )

        created_employees.append(employee_id)

        return employee_id

    try:
        yield create_employee

    finally:
        if created_employees:

            with SessionLocal.begin() as db:

                db.execute(
                    delete(AuthSession).where(
                        AuthSession.employee_id.in_(
                            created_employees
                        )
                    )
                )

                db.execute(
                    delete(EmployeeRole).where(
                        EmployeeRole.employee_id.in_(
                            created_employees
                        )
                    )
                )

                # Delete dependent leave records before their parent employees.
                db.execute(
                    delete(LeaveBalance).where(
                        LeaveBalance.employee_id.in_(
                            created_employees
                        )
                    )
                )

                db.execute(
                    delete(Employee).where(
                        Employee.employee_id.in_(
                            created_employees
                        )
                    )
                )


def test_employee_can_read_own_leave(
    employee_factory,
):
    employee_id = employee_factory("employee")

    token = login_employee(
        employee_id,
        TEST_PASSWORD,
    )

    result = authorize_leave_read(
        token,
        employee_id,
    )

    assert result == employee_id


def test_default_target_is_authenticated_employee(
    employee_factory,
):
    employee_id = employee_factory("employee")

    token = login_employee(
        employee_id,
        TEST_PASSWORD,
    )

    result = authorize_leave_read(token)

    assert result == employee_id


@pytest.mark.parametrize(
    "role_name",
    [
        "employee",
        "it_support",
        "developer",
    ],
)
def test_unauthorized_cross_employee_access(
    employee_factory,
    role_name,
):
    employee_id = employee_factory(role_name)
    other_employee = employee_factory("employee")

    token = login_employee(
        employee_id,
        TEST_PASSWORD,
    )

    with pytest.raises(AuthorizationError):
        authorize_leave_read(
            token,
            other_employee,
        )


def test_hr_admin_can_read_other_employee_leave(
    employee_factory,
):
    hr_employee = employee_factory("hr_admin")
    other_employee = employee_factory("employee")

    token = login_employee(
        hr_employee,
        TEST_PASSWORD,
    )

    result = authorize_leave_read(
        token,
        other_employee,
    )

    assert result == other_employee


def test_employee_without_roles_is_denied(
    employee_factory,
):
    employee_id = employee_factory("employee")

    token = login_employee(
        employee_id,
        TEST_PASSWORD,
    )

    with SessionLocal.begin() as db:

        db.execute(
            delete(EmployeeRole).where(
                EmployeeRole.employee_id
                == employee_id
            )
        )

    with pytest.raises(
        (AuthorizationError, TokenError)
    ):
        authorize_leave_read(
            token,
            employee_id,
        )


def test_invalid_token_is_denied():

    with pytest.raises(TokenError):
        authorize_leave_read(
            "invalid-fake-token",
            "E102",
        )


def test_revoked_session_is_denied(
    employee_factory,
):
    employee_id = employee_factory("employee")

    token = login_employee(
        employee_id,
        TEST_PASSWORD,
    )

    logout_employee(token)

    with pytest.raises(TokenError):
        authorize_leave_read(
            token,
            employee_id,
        )


def test_role_downgrade_after_login(
    employee_factory,
):
    employee_id = employee_factory("hr_admin")
    other_employee = employee_factory("employee")

    token = login_employee(
        employee_id,
        TEST_PASSWORD,
    )

    # Before role change, HR access is allowed.
    assert authorize_leave_read(
        token,
        other_employee,
    ) == other_employee

    # Replace HR administrator role with employee role.
    with SessionLocal.begin() as db:

        employee_role_id = db.scalar(
            select(Role.id).where(
                Role.name == "employee"
            )
        )

        db.execute(
            delete(EmployeeRole).where(
                EmployeeRole.employee_id
                == employee_id
            )
        )

        db.add(
            EmployeeRole(
                employee_id=employee_id,
                role_id=employee_role_id,
            )
        )

    # Same token, but privileged access is now denied.
    with pytest.raises(AuthorizationError):
        authorize_leave_read(
            token,
            other_employee,
        )

    # Own-record access must still work.
    assert authorize_leave_read(
        token,
        employee_id,
    ) == employee_id


def test_employee_id_normalization(
    employee_factory,
):
    employee_id = employee_factory("employee")

    token = login_employee(
        employee_id,
        TEST_PASSWORD,
    )

    result = authorize_leave_read(
        token,
        f"  {employee_id.lower()}  ",
    )

    assert result == employee_id


def test_authorized_policy_access(
    employee_factory,
):
    employee_id = employee_factory("employee")

    token = login_employee(
        employee_id,
        TEST_PASSWORD,
    )

    assert authorize_policy_read(token) is None


def get_latest_audit_event(
    employee_id: str,
):
    """
    Retrieve the latest audit event for
    a specific test employee.
    """

    with SessionLocal() as db:

        statement = (
            select(AuditLog)
            .where(
                AuditLog.actor_employee_id
                == employee_id
            )
            .order_by(AuditLog.id.desc())
            .limit(1)
        )

        return db.scalar(statement)


def test_audit_records_allowed_access(
    employee_factory,
):
    employee_id = employee_factory("employee")

    token = login_employee(
        employee_id,
        TEST_PASSWORD,
    )

    authorize_leave_read(
        token,
        employee_id,
    )

    event = get_latest_audit_event(employee_id)

    assert event is not None
    assert event.action == "leave:read"
    assert event.outcome == "allowed"
    assert event.reason == "own_record"
    assert event.target_employee_id == employee_id


def test_audit_records_denied_access(
    employee_factory,
):
    employee_id = employee_factory("employee")
    other_employee = employee_factory("employee")

    token = login_employee(
        employee_id,
        TEST_PASSWORD,
    )

    with pytest.raises(AuthorizationError):
        authorize_leave_read(
            token,
            other_employee,
        )

    event = get_latest_audit_event(employee_id)

    assert event is not None
    assert event.outcome == "denied"
    assert event.reason == "insufficient_permission"
    assert event.target_employee_id == other_employee


def test_audit_records_hr_access(
    employee_factory,
):
    hr_employee = employee_factory("hr_admin")
    other_employee = employee_factory("employee")

    token = login_employee(
        hr_employee,
        TEST_PASSWORD,
    )

    authorize_leave_read(
        token,
        other_employee,
    )

    event = get_latest_audit_event(hr_employee)

    assert event is not None
    assert event.outcome == "allowed"
    assert event.reason == "global_permission"
    assert event.target_employee_id == other_employee


def test_audit_records_invalid_session():

    with SessionLocal() as db:

        previous_id = db.scalar(
            select(func.max(AuditLog.id))
        ) or 0

    with pytest.raises(TokenError):
        authorize_leave_read(
            "invalid-fictional-token",
            "E102",
        )

    with SessionLocal() as db:

        event = db.scalar(
            select(AuditLog)
            .where(
                AuditLog.id > previous_id,
                AuditLog.reason == "invalid_session",
            )
            .order_by(AuditLog.id.desc())
            .limit(1)
        )

        assert event is not None
        assert event.outcome == "denied"
        assert event.actor_employee_id is None
        assert event.target_employee_id is None


def test_audit_sanitizes_invalid_target(
    employee_factory,
):
    employee_id = employee_factory("employee")

    token = login_employee(
        employee_id,
        TEST_PASSWORD,
    )

    invalid_target = "private-data@example.com"

    with pytest.raises(AuthorizationError):
        authorize_leave_read(
            token,
            invalid_target,
        )

    event = get_latest_audit_event(employee_id)

    assert event is not None
    assert event.outcome == "denied"
    assert event.reason == "invalid_target"
    assert event.target_employee_id is None


def test_audit_records_policy_access(
    employee_factory,
):
    employee_id = employee_factory("employee")

    token = login_employee(
        employee_id,
        TEST_PASSWORD,
    )

    authorize_policy_read(token)

    event = get_latest_audit_event(employee_id)

    assert event is not None
    assert event.action == "policy:read"
    assert event.outcome == "allowed"
    assert event.reason == "permission_granted"


def test_audit_failure_blocks_authorization(
    employee_factory,
    monkeypatch,
):
    employee_id = employee_factory("employee")

    token = login_employee(
        employee_id,
        TEST_PASSWORD,
    )

    def simulate_audit_failure(**kwargs):
        raise RuntimeError(
            "Simulated audit service failure"
        )

    monkeypatch.setattr(
        "src.helpdesk.security.authorization."
        "record_audit_event",
        simulate_audit_failure,
    )

    with pytest.raises(
        RuntimeError,
        match="Simulated audit service failure",
    ):
        authorize_leave_read(
            token,
            employee_id,
        )

def create_test_leave_balance(
    employee_id: str,
):
    """
    Create a predictable annual leave record
    for an isolated test employee.
    """

    with SessionLocal.begin() as db:

        leave_type_id = db.scalar(
            select(LeaveType.id).where(
                LeaveType.name == "annual"
            )
        )

        assert leave_type_id is not None

        db.add(
            LeaveBalance(
                employee_id=employee_id,
                leave_type_id=leave_type_id,
                year=2026,
                total_days=24,
                used_days=8,
            )
        )


def test_service_returns_own_leave_balance(
    employee_factory,
):
    employee_id = employee_factory("employee")

    create_test_leave_balance(employee_id)

    token = login_employee(
        employee_id,
        TEST_PASSWORD,
    )

    result = leave_service.get_leave_balances(
        token,
        year=2026,
    )

    assert result.employee_id == employee_id
    assert len(result.balances) == 1

    balance = result.balances[0]

    assert balance.leave_type == "annual"
    assert balance.total_days == 24
    assert balance.used_days == 8
    assert balance.remaining_days == 16


def test_service_allows_hr_access(
    employee_factory,
):
    hr_employee = employee_factory("hr_admin")
    employee_id = employee_factory("employee")

    create_test_leave_balance(employee_id)

    token = login_employee(
        hr_employee,
        TEST_PASSWORD,
    )

    result = leave_service.get_leave_balances(
        token,
        employee_id,
        year=2026,
    )

    assert result.employee_id == employee_id
    assert result.balances[0].remaining_days == 16


def test_service_denies_other_employee_access(
    employee_factory,
):
    employee_id = employee_factory("employee")
    other_employee = employee_factory("employee")

    create_test_leave_balance(other_employee)

    token = login_employee(
        employee_id,
        TEST_PASSWORD,
    )

    with pytest.raises(AuthorizationError):

        leave_service.get_leave_balances(
            token,
            other_employee,
            year=2026,
        )


def test_service_handles_missing_leave_records(
    employee_factory,
):
    employee_id = employee_factory("employee")

    token = login_employee(
        employee_id,
        TEST_PASSWORD,
    )

    result = leave_service.get_leave_balances(
        token,
        year=2026,
    )

    assert result.employee_id == employee_id
    assert result.balances == []


def test_service_blocks_revocation_after_approval(
    employee_factory,
    monkeypatch,
):
    employee_id = employee_factory("employee")

    create_test_leave_balance(employee_id)

    token = login_employee(
        employee_id,
        TEST_PASSWORD,
    )

    original_authorize = (
        leave_service.authorize_leave_read
    )

    def authorize_then_revoke(*args, **kwargs):

        approved_employee = original_authorize(
            *args,
            **kwargs,
        )

        logout_employee(token)

        return approved_employee

    monkeypatch.setattr(
        leave_service,
        "authorize_leave_read",
        authorize_then_revoke,
    )

    with pytest.raises(AuthorizationError):

        leave_service.get_leave_balances(
            token,
            year=2026,
        )


def test_service_blocks_role_change_after_approval(
    employee_factory,
    monkeypatch,
):
    hr_employee = employee_factory("hr_admin")
    other_employee = employee_factory("employee")

    create_test_leave_balance(other_employee)

    token = login_employee(
        hr_employee,
        TEST_PASSWORD,
    )

    original_authorize = (
        leave_service.authorize_leave_read
    )

    def authorize_then_change_role(
        *args,
        **kwargs,
    ):

        approved_employee = original_authorize(
            *args,
            **kwargs,
        )

        with SessionLocal.begin() as db:

            employee_role_id = db.scalar(
                select(Role.id).where(
                    Role.name == "employee"
                )
            )

            db.execute(
                delete(EmployeeRole).where(
                    EmployeeRole.employee_id
                    == hr_employee
                )
            )

            db.add(
                EmployeeRole(
                    employee_id=hr_employee,
                    role_id=employee_role_id,
                )
            )

        return approved_employee

    monkeypatch.setattr(
        leave_service,
        "authorize_leave_read",
        authorize_then_change_role,
    )

    with pytest.raises(AuthorizationError):

        leave_service.get_leave_balances(
            token,
            other_employee,
            year=2026,
        )


def test_service_returns_safe_profile(
    employee_factory,
):
    employee_id = employee_factory("employee")

    token = login_employee(
        employee_id,
        TEST_PASSWORD,
    )

    profile = get_my_profile(token)

    data = profile.model_dump()

    assert data["employee_id"] == employee_id

    assert set(data.keys()) == {
        "employee_id",
        "full_name",
        "department",
    }

    assert "password_hash" not in data
    assert "access_token" not in data


def test_service_blocks_revoked_profile_access(
    employee_factory,
):
    employee_id = employee_factory("employee")

    token = login_employee(
        employee_id,
        TEST_PASSWORD,
    )

    logout_employee(token)

    with pytest.raises(AuthorizationError):

        get_my_profile(token)



def test_mcp_tool_discovery(
    employee_factory,
):
    employee_id = employee_factory("employee")

    token = login_employee(
        employee_id,
        TEST_PASSWORD,
    )

    async def run_test():

        server = create_mcp_server(token)

        async with Client(server) as client:

            await client.ping()

            tools = await client.list_tools()

            tool_names = {
                tool.name for tool in tools
            }

            assert tool_names == {
                "get_my_profile",
                "get_my_leave_balance",
                "get_employee_leave_balance",
            }

            # Verify that the tool schemas do not
            # expose authentication credentials.
            for tool in tools:

                schema = tool.model_dump(
                    by_alias=True
                )

                input_schema = schema.get(
                    "inputSchema",
                    schema.get("input_schema", {}),
                )

                assert input_schema

                properties = input_schema.get(
                    "properties",
                    {},
                )

                assert "access_token" not in properties
                assert "password" not in properties
                assert "jwt_secret" not in properties

    asyncio.run(run_test())


def test_mcp_returns_actual_employee_data(
    employee_factory,
):
    employee_id = employee_factory("employee")

    create_test_leave_balance(employee_id)

    token = login_employee(
        employee_id,
        TEST_PASSWORD,
    )

    async def run_test():

        server = create_mcp_server(token)

        async with Client(server) as client:

            profile = await client.call_tool(
                "get_my_profile",
                {},
            )

            assert (
                profile.structured_content["employee_id"]
                == employee_id
            )

            assert set(
                profile.structured_content.keys()
            ) == {
                "employee_id",
                "full_name",
                "department",
            }

            result = await client.call_tool(
                "get_my_leave_balance",
                {"year": 2026},
            )

            data = result.structured_content

            assert data["employee_id"] == employee_id

            balance = data["balances"][0]

            assert balance["total_days"] == 24
            assert balance["used_days"] == 8
            assert balance["remaining_days"] == 16

    asyncio.run(run_test())


def test_mcp_denies_cross_employee_access(
    employee_factory,
):
    employee_id = employee_factory("employee")
    other_employee = employee_factory("employee")

    create_test_leave_balance(other_employee)

    token = login_employee(
        employee_id,
        TEST_PASSWORD,
    )

    async def run_test():

        async with Client(
            create_mcp_server(token)
        ) as client:

            result = await client.call_tool(
                "get_employee_leave_balance",
                {
                    "employee_id": other_employee,
                    "year": 2026,
                },
                raise_on_error=False,
            )

            assert result.is_error

    asyncio.run(run_test())


def test_mcp_allows_hr_access(
    employee_factory,
):
    hr_employee = employee_factory("hr_admin")
    other_employee = employee_factory("employee")

    create_test_leave_balance(other_employee)

    token = login_employee(
        hr_employee,
        TEST_PASSWORD,
    )

    async def run_test():

        async with Client(
            create_mcp_server(token)
        ) as client:

            result = await client.call_tool(
                "get_employee_leave_balance",
                {
                    "employee_id": other_employee,
                    "year": 2026,
                },
            )

            data = result.structured_content

            assert (
                data["employee_id"]
                == other_employee
            )

            assert (
                data["balances"][0]["remaining_days"]
                == 16
            )

    asyncio.run(run_test())


def test_mcp_token_injection_cannot_override_identity(
    employee_factory,
):
    employee_id = employee_factory("employee")

    token = login_employee(
        employee_id,
        TEST_PASSWORD,
    )

    async def run_test():

        async with Client(
            create_mcp_server(token)
        ) as client:

            result = await client.call_tool(
                "get_my_profile",
                {
                    "access_token":
                        "fictional-injected-token",
                },
                raise_on_error=False,
            )

            # Extra arguments may be rejected or ignored.
            # They must never change the session identity.
            if not result.is_error:

                assert (
                    result.structured_content["employee_id"]
                    == employee_id
                )

    asyncio.run(run_test())


def test_mcp_rejects_revoked_session(
    employee_factory,
):
    employee_id = employee_factory("employee")

    token = login_employee(
        employee_id,
        TEST_PASSWORD,
    )

    async def run_test():

        async with Client(
            create_mcp_server(token)
        ) as client:

            first_result = await client.call_tool(
                "get_my_profile",
                {},
            )

            assert (
                first_result.structured_content["employee_id"]
                == employee_id
            )

            # Revoke the session while the MCP
            # connection is still open.
            logout_employee(token)

            revoked_result = await client.call_tool(
                "get_my_profile",
                {},
                raise_on_error=False,
            )

            assert revoked_result.is_error

    asyncio.run(run_test())


def test_mcp_isolates_employee_sessions(
    employee_factory,
):
    first_employee = employee_factory("employee")
    second_employee = employee_factory("employee")

    first_token = login_employee(
        first_employee,
        TEST_PASSWORD,
    )

    second_token = login_employee(
        second_employee,
        TEST_PASSWORD,
    )

    async def read_profile(token):

        async with Client(
            create_mcp_server(token)
        ) as client:

            result = await client.call_tool(
                "get_my_profile",
                {},
            )

            return result.structured_content

    async def run_test():

        first_profile, second_profile = (
            await asyncio.gather(
                read_profile(first_token),
                read_profile(second_token),
            )
        )

        assert (
            first_profile["employee_id"]
            == first_employee
        )

        assert (
            second_profile["employee_id"]
            == second_employee
        )

        assert (
            first_profile["employee_id"]
            != second_profile["employee_id"]
        )

    asyncio.run(run_test())


def test_mcp_real_stdio_transport(
    employee_factory,
):
    employee_id = employee_factory("employee")

    create_test_leave_balance(employee_id)

    token = login_employee(
        employee_id,
        TEST_PASSWORD,
    )

    async def run_test():

        async with create_mcp_client(token) as client:

            await client.ping()

            tools = await client.list_tools()

            assert len(tools) == 3

            result = await client.call_tool(
                "get_my_leave_balance",
                {"year": 2026},
            )

            data = result.structured_content

            assert data["employee_id"] == employee_id

            assert (
                data["balances"][0]["remaining_days"]
                == 16
            )

    asyncio.run(run_test())

# ==============================================
# Authenticated ticket MCP integration tests
# ==============================================

from src.helpdesk.database.models import (
    TicketDraft,
    SupportTicket,
)

from src.helpdesk.mcp.ticket_client import (
    discover_ticket_tools,
    call_ticket_agent_tool,
    submit_ticket_decision,
    TicketMCPError,
)


def remove_test_ticket_records(
    employee_ids: list[str],
) -> None:

    """
    Remove only tickets belonging to employees
    created by the current integration test.
    """

    with SessionLocal.begin() as db:

        database_name = db.scalar(
            select(func.current_database())
        )

        if database_name != "helpdesk_test":

            raise RuntimeError(
                "Test database required."
            )

        draft_ids = db.scalars(

            select(TicketDraft.draft_id)

            .where(
                TicketDraft.employee_id.in_(
                    employee_ids
                )
            )

        ).all()

        if draft_ids:

            db.execute(

                delete(SupportTicket)

                .where(
                    SupportTicket.draft_id.in_(
                        draft_ids
                    )
                )
            )

            db.execute(

                delete(TicketDraft)

                .where(
                    TicketDraft.draft_id.in_(
                        draft_ids
                    )
                )
            )


def create_mcp_test_draft(
    access_token: str,
) -> dict:

    return call_ticket_agent_tool(

        access_token=access_token,

        tool_name="create_ticket_draft",

        arguments={

            "title": "MCP integration test",

            "description": (
                "Company laptop requires inspection."
            ),

            "category": "it",

            "priority": "medium",
        },
    )


def test_ticket_mcp_real_authenticated_workflow(
    employee_factory,
):

    employee_id = employee_factory(
        "employee"
    )

    token = login_employee(
        employee_id,
        TEST_PASSWORD,
    )

    try:

        draft = create_mcp_test_draft(
            token
        )

        assert draft["employee_id"] == employee_id

        assert draft["status"] == "pending"

        ticket = submit_ticket_decision(

            access_token=token,

            draft_id=draft["draft_id"],

            decision="confirm",
        )

        assert ticket["status"] == "open"

        assert ticket["employee_id"] == employee_id

        repeated = submit_ticket_decision(

            access_token=token,

            draft_id=draft["draft_id"],

            decision="confirm",
        )

        assert (

            repeated["ticket_id"]

            == ticket["ticket_id"]
        )

        records = call_ticket_agent_tool(

            access_token=token,

            tool_name="list_my_tickets",
        )

        assert any(

            record["ticket_id"]
            == ticket["ticket_id"]

            for record in records["tickets"]
        )

        with SessionLocal() as db:

            count = db.scalar(

                select(func.count())

                .select_from(SupportTicket)

                .where(
                    SupportTicket.draft_id
                    == draft["draft_id"]
                )
            )

        assert count == 1

    finally:

        try:

            logout_employee(token)

        finally:

            remove_test_ticket_records(
                [employee_id]
            )


def test_ticket_mcp_actual_tool_isolation(
    employee_factory,
):

    employee_id = employee_factory(
        "employee"
    )

    token = login_employee(
        employee_id,
        TEST_PASSWORD,
    )

    try:

        agent_tools = asyncio.run(

            discover_ticket_tools(
                token,
                mode="agent",
            )
        )

        approval_tools = asyncio.run(

            discover_ticket_tools(
                token,
                mode="approval",
            )
        )

        assert set(agent_tools) == {

            "create_ticket_draft",

            "list_my_tickets",
        }

        assert set(approval_tools) == {

            "confirm_ticket",

            "cancel_ticket_draft",
        }

        assert not (

            set(agent_tools)

            & set(approval_tools)
        )

        draft = create_mcp_test_draft(
            token
        )

        with pytest.raises(TicketMCPError):

            call_ticket_agent_tool(

                access_token=token,

                tool_name="confirm_ticket",

                arguments={

                    "draft_id": draft["draft_id"],
                },
            )

        # Confirm that the blocked operation
        # did not change the database.

        with SessionLocal() as db:

            record = db.get(
                TicketDraft,
                draft["draft_id"],
            )

            assert record.status == "pending"

            count = db.scalar(

                select(func.count())

                .select_from(SupportTicket)

                .where(
                    SupportTicket.draft_id
                    == draft["draft_id"]
                )
            )

            assert count == 0

    finally:

        try:

            logout_employee(token)

        finally:

            remove_test_ticket_records(
                [employee_id]
            )


def test_ticket_mcp_cross_employee_access(
    employee_factory,
):

    owner_id = employee_factory(
        "employee"
    )

    other_id = employee_factory(
        "employee"
    )

    owner_token = login_employee(
        owner_id,
        TEST_PASSWORD,
    )

    other_token = login_employee(
        other_id,
        TEST_PASSWORD,
    )

    try:

        draft = create_mcp_test_draft(
            owner_token
        )

        with pytest.raises(TicketMCPError):

            submit_ticket_decision(

                access_token=other_token,

                draft_id=draft["draft_id"],

                decision="confirm",
            )

        with SessionLocal() as db:

            record = db.get(
                TicketDraft,
                draft["draft_id"],
            )

            assert record.status == "pending"

        ticket = submit_ticket_decision(

            access_token=owner_token,

            draft_id=draft["draft_id"],

            decision="confirm",
        )

        other_records = call_ticket_agent_tool(

            access_token=other_token,

            tool_name="list_my_tickets",
        )

        assert all(

            record["ticket_id"]
            != ticket["ticket_id"]

            for record in other_records["tickets"]
        )

    finally:

        try:

            logout_employee(owner_token)

        finally:

            try:

                logout_employee(other_token)

            finally:

                remove_test_ticket_records(
                    [owner_id, other_id]
                )


def test_ticket_mcp_revoked_session(
    employee_factory,
):

    employee_id = employee_factory(
        "employee"
    )

    token = login_employee(
        employee_id,
        TEST_PASSWORD,
    )

    try:

        draft = create_mcp_test_draft(
            token
        )

        logout_employee(token)

        with pytest.raises(TicketMCPError):

            submit_ticket_decision(

                access_token=token,

                draft_id=draft["draft_id"],

                decision="confirm",
            )

        with SessionLocal() as db:

            record = db.get(
                TicketDraft,
                draft["draft_id"],
            )

            assert record.status == "pending"

            count = db.scalar(

                select(func.count())

                .select_from(SupportTicket)

                .where(
                    SupportTicket.draft_id
                    == draft["draft_id"]
                )
            )

            assert count == 0

    finally:

        try:

            logout_employee(token)

        finally:

            remove_test_ticket_records(
                [employee_id]
            )