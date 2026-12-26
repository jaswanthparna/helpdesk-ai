import pytest

from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError

from src.helpdesk.database.connection import SessionLocal
from src.helpdesk.database.models import (
    Department,
    Employee,
    Role,
    EmployeeRole,
    LeaveType,
    LeaveBalance,
)
from src.helpdesk.database.seed import seed_database


# Safety check: prevent tests from running on development DB

@pytest.fixture(scope="session", autouse=True)
def verify_test_database():

    with SessionLocal() as session:

        database = session.scalar(
            text("SELECT current_database()")
        )

        if database != "helpdesk_test":

            pytest.fail(
                "Tests must run against helpdesk_test only!"
            )


# Each test receives its own database session

@pytest.fixture
def db_session():

    with SessionLocal() as session:

        try:
            yield session

        finally:
            session.rollback()


# Test 1: Employee count

def test_employee_count(db_session):

    count = db_session.scalar(
        select(func.count()).select_from(Employee)
    )

    assert count == 50


# Test 2: Department count

def test_department_count(db_session):

    count = db_session.scalar(
        select(func.count()).select_from(Department)
    )

    assert count == 6


# Test 3: Role count

def test_role_count(db_session):

    count = db_session.scalar(
        select(func.count()).select_from(Role)
    )

    assert count == 4


# Test 4: Retrieve employee

def test_employee_lookup(db_session):

    employee = db_session.get(Employee, "E102")

    assert employee is not None
    assert employee.full_name == "Jaswanth"
    assert employee.department.name == "Engineering"


# Test 5: Employee role

def test_employee_role(db_session):

    employee = db_session.get(Employee, "E102")

    assert employee is not None

    roles = [role.name for role in employee.roles]

    assert "employee" in roles
    assert "hr_admin" not in roles


# Test 6: Verify annual leave balance

def test_annual_leave_balance(db_session):

    balance = db_session.scalar(
        select(LeaveBalance)
        .join(LeaveType)
        .where(
            LeaveBalance.employee_id == "E102",
            LeaveBalance.year == 2026,
            LeaveType.name == "annual",
        )
    )

    assert balance is not None
    assert balance.total_days == 24
    assert balance.used_days == 8
    assert balance.remaining_days == 16


# Test 7: Reject invalid leave balance

def test_invalid_leave_balance(db_session):

    leave_type = db_session.scalar(
        select(LeaveType).where(
            LeaveType.name == "annual"
        )
    )

    assert leave_type is not None

    invalid_balance = LeaveBalance(
        employee_id="E102",
        leave_type_id=leave_type.id,
        year=2099,
        total_days=24,
        used_days=30,
    )

    db_session.add(invalid_balance)

    with pytest.raises(IntegrityError):

        db_session.flush()


# Test 8: Reject negative leave allocation

def test_negative_leave_balance(db_session):

    leave_type = db_session.scalar(
        select(LeaveType).where(
            LeaveType.name == "annual"
        )
    )

    assert leave_type is not None

    invalid_balance = LeaveBalance(
        employee_id="E102",
        leave_type_id=leave_type.id,
        year=2099,
        total_days=-24,
        used_days=0,
    )

    db_session.add(invalid_balance)

    with pytest.raises(IntegrityError):

        db_session.flush()


# Test 9: Reject duplicate employee IDs

def test_duplicate_employee(db_session):

    department = db_session.scalar(
        select(Department).where(
            Department.name == "Engineering"
        )
    )

    assert department is not None

    duplicate_employee = Employee(
        employee_id="E102",
        full_name="Duplicate Employee",
        department_id=department.id,
        is_active=True,
    )

    db_session.add(duplicate_employee)

    with pytest.raises(IntegrityError):

        db_session.flush()


# Test 10: Verify repeatable seeding

def test_seed_idempotency():

    seed_database()
    seed_database()

    with SessionLocal() as session:

        expected_counts = {
            Department: 6,
            Employee: 50,
            Role: 4,
            EmployeeRole: 50,
            LeaveType: 3,
            # 50 employees, 3 leave types, 2 years
            LeaveBalance: 300,
        }

        for model, expected in expected_counts.items():

            actual = session.scalar(
                select(func.count()).select_from(model)
            )

            assert actual == expected