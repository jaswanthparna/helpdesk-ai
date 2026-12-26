import random

from sqlalchemy import select

from ..core.config import settings
from .connection import SessionLocal
from .models import (
    Department,
    Employee,
    EmployeeRole,
    Role,
    LeaveType,
    LeaveBalance,
)


DEPARTMENTS = [
    "Engineering",
    "Human Resources",
    "IT Support",
    "Finance",
    "Operations",
    "Administration",
]

ROLES = [
    "employee",
    "hr_admin",
    "it_support",
    "developer",
]

LEAVE_TYPES = {
    "annual": 24,
    "sick": 12,
    "casual": 8,
}

SPECIAL_EMPLOYEES = {
    101: ("Arjun Kumar", "Human Resources", "hr_admin"),
    102: ("Jaswanth", "Engineering", "employee"),
    103: ("Rahul Sharma", "IT Support", "it_support"),
    104: ("Priya Reddy", "Engineering", "developer"),
}

YEAR = 2026

# The same fictional balances are created for both years,
# so the demo keeps working after the new year.
YEARS = (YEAR, YEAR + 1)


def seed_database() -> None:

    if not settings.DEMO_MODE:
        raise RuntimeError(
            "Database seeding is only allowed in demo mode."
        )

    rng = random.Random(42)

    with SessionLocal.begin() as session:

        # 1. Create departments

        departments = {}

        for name in DEPARTMENTS:

            department = session.scalar(
                select(Department).where(
                    Department.name == name
                )
            )

            if department is None:

                department = Department(name=name)

                session.add(department)
                session.flush()

            departments[name] = department

        # 2. Create roles

        roles = {}

        for name in ROLES:

            role = session.scalar(
                select(Role).where(Role.name == name)
            )

            if role is None:

                role = Role(name=name)

                session.add(role)
                session.flush()

            roles[name] = role

        # 3. Create leave types

        leave_types = {}

        for name in LEAVE_TYPES:

            leave_type = session.scalar(
                select(LeaveType).where(
                    LeaveType.name == name
                )
            )

            if leave_type is None:

                leave_type = LeaveType(name=name)

                session.add(leave_type)
                session.flush()

            leave_types[name] = leave_type

        # 4. Create employees

        for number in range(101, 151):

            employee_id = f"E{number}"

            if number in SPECIAL_EMPLOYEES:

                name, department_name, role_name = (
                    SPECIAL_EMPLOYEES[number]
                )

            else:

                name = f"Demo Employee {number}"
                department_name = rng.choice(DEPARTMENTS)
                role_name = "employee"

            employee = session.get(
                Employee,
                employee_id,
            )

            new_employee = employee is None

            if new_employee:

                employee = Employee(
                    employee_id=employee_id,
                    full_name=name,
                    department_id=departments[
                        department_name
                    ].id,
                    is_active=True,
                )

                session.add(employee)
                session.flush()

                # 5. Assign initial role to new employees only

                session.add(
                    EmployeeRole(
                        employee_id=employee_id,
                        role_id=roles[role_name].id,
                    )
                )

            # 6. Create leave balances

            for leave_name, total_days in LEAVE_TYPES.items():

                leave_type = leave_types[leave_name]

                used_days = rng.randint(0, total_days // 2)

                if employee_id == "E102" and leave_name == "annual":
                    used_days = 8

                for year in YEARS:

                    balance = session.scalar(
                        select(LeaveBalance).where(
                            LeaveBalance.employee_id
                            == employee_id,
                            LeaveBalance.leave_type_id
                            == leave_type.id,
                            LeaveBalance.year == year,
                        )
                    )

                    if balance is None:

                        session.add(
                            LeaveBalance(
                                employee_id=employee_id,
                                leave_type_id=leave_type.id,
                                year=year,
                                total_days=total_days,
                                used_days=used_days,
                            )
                        )

    print("Database seeding completed successfully!")


if __name__ == "__main__":
    seed_database()