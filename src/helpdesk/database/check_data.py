from sqlalchemy import select, func

from .connection import SessionLocal
from .models import (
    Department,
    Employee,
    Role,
    EmployeeRole,
    LeaveType,
    LeaveBalance,
)


def check_data() -> None:

    with SessionLocal() as session:

        models = [
            Department,
            Employee,
            Role,
            EmployeeRole,
            LeaveType,
            LeaveBalance,
        ]

        print("\nDATABASE RECORD COUNTS")
        print("-" * 40)

        for model in models:

            count = session.scalar(
                select(func.count()).select_from(model)
            )

            print(f"{model.__tablename__}: {count}")

        employee = session.get(Employee, "E102")

        if employee is None:
            raise RuntimeError("Employee E102 not found.")

        print("\nEMPLOYEE DETAILS")
        print("-" * 40)

        print(f"Employee ID: {employee.employee_id}")
        print(f"Name: {employee.full_name}")
        print(f"Department: {employee.department.name}")

        role_names = [role.name for role in employee.roles]

        print(f"Roles: {', '.join(role_names)}")

        print("\nLEAVE BALANCES")
        print("-" * 40)

        for balance in employee.leave_balances:

            print(
                f"{balance.leave_type.name}: "
                f"Total={balance.total_days}, "
                f"Used={balance.used_days}, "
                f"Remaining={balance.remaining_days}"
            )

        annual_balance = session.scalar(
            select(LeaveBalance)
            .join(LeaveType)
            .where(
                LeaveBalance.employee_id == "E102",
                LeaveBalance.year == 2026,
                LeaveType.name == "annual",
            )
        )

        assert annual_balance is not None

        assert annual_balance.total_days == 24
        assert annual_balance.used_days == 8
        assert annual_balance.remaining_days == 16

        print("\nE102 annual leave test passed!")


if __name__ == "__main__":
    check_data()