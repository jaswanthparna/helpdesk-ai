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