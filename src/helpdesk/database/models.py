from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
    func,
    Index,
)

from sqlalchemy.orm import Mapped, mapped_column, relationship

from .connection import Base

from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column
# Department Model

class Department(Base):

    __tablename__ = "departments"

    id: Mapped[int] = mapped_column(primary_key=True)

    name: Mapped[str] = mapped_column(
        String(100),
        unique=True,
        nullable=False,
    )

    description: Mapped[str | None] = mapped_column(
        String(500)
    )

    employees: Mapped[list["Employee"]] = relationship(
        back_populates="department"
    )


# Role Model

class Role(Base):

    __tablename__ = "roles"

    id: Mapped[int] = mapped_column(primary_key=True)

    name: Mapped[str] = mapped_column(
        String(50),
        unique=True,
        nullable=False,
    )

    description: Mapped[str | None] = mapped_column(
        String(500)
    )


# Employee Model

class Employee(Base):

    __tablename__ = "employees"

    employee_id: Mapped[str] = mapped_column(
        String(20),
        primary_key=True,
    )

    full_name: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
    )

    department_id: Mapped[int] = mapped_column(
        ForeignKey("departments.id"),
        index=True,
    )

    password_hash: Mapped[str | None] = mapped_column(
        String(255)
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )

    department: Mapped["Department"] = relationship(
        back_populates="employees"
    )

    roles: Mapped[list["Role"]] = relationship(
        secondary="employee_roles"
    )

    leave_balances: Mapped[list["LeaveBalance"]] = relationship(
        back_populates="employee"
    )


# Employee Role Mapping

class EmployeeRole(Base):

    __tablename__ = "employee_roles"

    employee_id: Mapped[str] = mapped_column(
        ForeignKey("employees.employee_id"),
        primary_key=True,
    )

    role_id: Mapped[int] = mapped_column(
        ForeignKey("roles.id"),
        primary_key=True,
    )


# Leave Type Model

class LeaveType(Base):

    __tablename__ = "leave_types"

    id: Mapped[int] = mapped_column(primary_key=True)

    name: Mapped[str] = mapped_column(
        String(50),
        unique=True,
        nullable=False,
    )


# Leave Balance Model

class LeaveBalance(Base):

    __tablename__ = "leave_balances"

    __table_args__ = (
        UniqueConstraint(
            "employee_id",
            "leave_type_id",
            "year",
            name="uq_employee_leave_year",
        ),

        CheckConstraint(
            "total_days >= 0",
            name="ck_leave_total_positive",
        ),

        CheckConstraint(
            "used_days >= 0 AND used_days <= total_days",
            name="ck_leave_used_valid",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    employee_id: Mapped[str] = mapped_column(
        ForeignKey("employees.employee_id"),
        index=True,
    )

    leave_type_id: Mapped[int] = mapped_column(
        ForeignKey("leave_types.id")
    )

    year: Mapped[int] = mapped_column(Integer)

    total_days: Mapped[int] = mapped_column(Integer)

    used_days: Mapped[int] = mapped_column(
        Integer,
        default=0,
    )

    employee: Mapped["Employee"] = relationship(
        back_populates="leave_balances"
    )

    leave_type: Mapped["LeaveType"] = relationship()

    @property
    def remaining_days(self) -> int:
        return self.total_days - self.used_days


    # Authentication Session Model

class AuthSession(Base):

    __tablename__ = "auth_sessions"

    jti: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
    )

    employee_id: Mapped[str] = mapped_column(
        ForeignKey("employees.employee_id"),
        index=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )

    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )


class Permission(Base):
    __tablename__ = "permissions"

    code: Mapped[str] = mapped_column(
        String(80),
        primary_key=True,
    )

    description: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )


class RolePermission(Base):
    __tablename__ = "role_permissions"

    role_id: Mapped[int] = mapped_column(
        ForeignKey(
            "roles.id",
            ondelete="CASCADE",
        ),
        primary_key=True,
    )

    permission_code: Mapped[str] = mapped_column(
        ForeignKey(
            "permissions.code",
            ondelete="CASCADE",
        ),
        primary_key=True,
    )

class AuditLog(Base):
        __tablename__ = "audit_logs"

        __table_args__ = (
            CheckConstraint(
                "outcome IN ('allowed', 'denied')",
                name="ck_audit_logs_outcome",
            ),
            Index(
                "ix_audit_logs_actor_created_at",
                "actor_employee_id",
                "created_at",
            ),
        )

        id: Mapped[int] = mapped_column(
            Integer,
            primary_key=True,
        )

        event_id: Mapped[str] = mapped_column(
            String(36),
            unique=True,
            nullable=False,
        )

        actor_employee_id: Mapped[str | None] = (
            mapped_column(
                String(40),
                nullable=True,
            )
        )

        target_employee_id: Mapped[str | None] = (
            mapped_column(
                String(40),
                nullable=True,
            )
        )

        action: Mapped[str] = mapped_column(
            String(80),
            nullable=False,
        )

        outcome: Mapped[str] = mapped_column(
            String(20),
            nullable=False,
        )

        reason: Mapped[str] = mapped_column(
            String(80),
            nullable=False,
        )

        created_at: Mapped[datetime] = mapped_column(
            DateTime(timezone=True),
            server_default=func.now(),
            nullable=False,
            index=True,
        )