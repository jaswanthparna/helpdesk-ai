from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from sqlalchemy import delete, select, text

from src.helpdesk.database.connection import SessionLocal
from src.helpdesk.database.models import (
    AuthSession,
    Department,
    Employee,
    EmployeeRole,
    Role,
)
from src.helpdesk.security.passwords import hash_password
from src.helpdesk.security.authentication import (
    authenticate_employee,
)
from src.helpdesk.security.sessions import (
    login_employee,
    validate_session,
    logout_employee,
)
from src.helpdesk.security.tokens import (
    TokenError,
    create_access_token,
    verify_access_token,
)


TEST_PASSWORD = "Fictional-Session-Test-2026!"


# Prevent tests from running against the development database

@pytest.fixture(scope="session", autouse=True)
def verify_test_database():

    with SessionLocal() as session:

        database = session.scalar(
            text("SELECT current_database()")
        )

        if database != "helpdesk_test":
            pytest.fail(
                "Session tests require helpdesk_test."
            )


# Create a temporary employee for each test

@pytest.fixture
def test_employee():

    employee_id = f"T{uuid4().hex[:12]}".upper()
    
    with SessionLocal.begin() as session:

        department = session.scalar(
            select(Department).where(
                Department.name == "Engineering"
            )
        )

        role = session.scalar(
            select(Role).where(
                Role.name == "employee"
            )
        )

        assert department is not None
        assert role is not None

        employee = Employee(
            employee_id=employee_id,
            full_name="Session Test Employee",
            department_id=department.id,
            password_hash=hash_password(TEST_PASSWORD),
            is_active=True,
        )

        session.add(employee)
        session.flush()

        session.add(
            EmployeeRole(
                employee_id=employee_id,
                role_id=role.id,
            )
        )

    yield employee_id

    # Remove temporary test records

    with SessionLocal.begin() as session:

        session.execute(
            delete(AuthSession).where(
                AuthSession.employee_id == employee_id
            )
        )

        session.execute(
            delete(EmployeeRole).where(
                EmployeeRole.employee_id == employee_id
            )
        )

        session.execute(
            delete(Employee).where(
                Employee.employee_id == employee_id
            )
        )


# Test 1: Login creates a persistent session

def test_login_creates_session(test_employee):

    token = login_employee(
        test_employee,
        TEST_PASSWORD,
    )

    claims = verify_access_token(token)

    with SessionLocal() as session:

        auth_session = session.get(
            AuthSession,
            claims["jti"],
        )

        assert auth_session is not None
        assert auth_session.employee_id == test_employee
        assert auth_session.revoked_at is None


# Test 2: Incorrect passwords are rejected

def test_invalid_credentials(test_employee):

    with pytest.raises(TokenError):

        login_employee(
            test_employee,
            "incorrect-password",
        )


# Test 3: An active session returns the employee

def test_valid_session(test_employee):

    token = login_employee(
        test_employee,
        TEST_PASSWORD,
    )

    user = validate_session(token)

    assert user.employee_id == test_employee
    assert "employee" in user.roles


# Test 4: Logout revokes the session

def test_session_revocation(test_employee):

    token = login_employee(
        test_employee,
        TEST_PASSWORD,
    )

    logout_employee(token)

    with pytest.raises(TokenError, match="revoked"):

        validate_session(token)


# Test 5: Repeated logout is safe

def test_logout_idempotency(test_employee):

    token = login_employee(
        test_employee,
        TEST_PASSWORD,
    )

    logout_employee(token)
    logout_employee(token)

    with pytest.raises(TokenError, match="revoked"):

        validate_session(token)


# Test 6: Unregistered tokens cannot access the system

def test_unregistered_token(test_employee):

    user = authenticate_employee(
        test_employee,
        TEST_PASSWORD,
    )

    assert user is not None

    token = create_access_token(user)

    with pytest.raises(TokenError, match="not found"):

        validate_session(token)


# Test 7: Database session expiration

def test_expired_session(test_employee):

    token = login_employee(
        test_employee,
        TEST_PASSWORD,
    )

    claims = verify_access_token(token)

    with SessionLocal.begin() as session:

        auth_session = session.get(
            AuthSession,
            claims["jti"],
        )

        assert auth_session is not None

        auth_session.expires_at = (
            datetime.now(timezone.utc)
            - timedelta(minutes=1)
        )

    with pytest.raises(TokenError, match="expired"):

        validate_session(token)


# Test 8: Deactivated accounts lose access

def test_deactivated_employee(test_employee):

    token = login_employee(
        test_employee,
        TEST_PASSWORD,
    )

    with SessionLocal.begin() as session:

        employee = session.get(
            Employee,
            test_employee,
        )

        assert employee is not None

        employee.is_active = False

    with pytest.raises(
        TokenError,
        match="Account unavailable",
    ):

        validate_session(token)