from datetime import date, datetime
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
    ForeignKey,
)

from pgvector.sqlalchemy import VECTOR

from sqlalchemy import (
    Computed,
    Date,
    Text,
    UniqueConstraint,
    text,
)

from sqlalchemy.dialects.postgresql import TSVECTOR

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

class PolicyDocument(Base):
    """
    Permanent identity of a company policy.
    """

    __tablename__ = "policy_documents"

    __table_args__ = (
        CheckConstraint(
            "category IN ('hr', 'it')",
            name="ck_policy_documents_category",
        ),
    )

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
    )

    policy_code: Mapped[str] = mapped_column(
        String(60),
        unique=True,
        nullable=False,
    )

    category: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        index=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

class PolicyVersion(Base):
    """
    Version-controlled company policy content.
    """

    __tablename__ = "policy_versions"

    __table_args__ = (
        UniqueConstraint(
            "document_id",
            "version_number",
            name="uq_policy_document_version",
        ),
        CheckConstraint(
            "version_number > 0",
            name="ck_policy_version_positive",
        ),
        CheckConstraint(
            "status IN "
            "('draft', 'published', 'archived')",
            name="ck_policy_version_status",
        ),
        CheckConstraint(
            "embedding_dimension = 768",
            name="ck_policy_embedding_dimension",
        ),
        Index(
            "uq_policy_published_version",
            "document_id",
            unique=True,
            postgresql_where=text(
                "status = 'published'"
            ),
        ),
        Index(
            "ix_policy_versions_status_effective",
            "status",
            "effective_date",
        ),
    )

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
    )

    document_id: Mapped[int] = mapped_column(
        ForeignKey(
            "policy_documents.id",
            ondelete="CASCADE",
        ),
        nullable=False,
    )

    version_number: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    title: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    status: Mapped[str] = mapped_column(
        String(20),
        server_default="draft",
        nullable=False,
    )

    effective_date: Mapped[date] = mapped_column(
        Date,
        nullable=False,
    )

    source_path: Mapped[str] = mapped_column(
        String(500),
        nullable=False,
    )

    content_hash: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    raw_text: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    required_permission: Mapped[str] = mapped_column(
        ForeignKey("permissions.code"),
        nullable=False,
        server_default="policy:read",
    )

    embedding_model: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    embedding_dimension: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        server_default="768",
    )

    embedding_profile: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

class PolicyChunk(Base):
    """
    Searchable sections of versioned policies.
    """

    __tablename__ = "policy_chunks"

    __table_args__ = (
        UniqueConstraint(
            "version_id",
            "chunk_index",
            name="uq_policy_version_chunk",
        ),
        CheckConstraint(
            "chunk_index >= 0",
            name="ck_policy_chunk_index",
        ),
        CheckConstraint(
            "page_number IS NULL OR page_number > 0",
            name="ck_policy_chunk_page",
        ),
        CheckConstraint(
            "length(trim(content)) > 0",
            name="ck_policy_chunk_content",
        ),
        Index(
            "ix_policy_chunks_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={
                "embedding": "vector_cosine_ops",
            },
            postgresql_with={
                "m": 16,
                "ef_construction": 64,
            },
        ),
        Index(
            "ix_policy_chunks_search_gin",
            "search_vector",
            postgresql_using="gin",
        ),
    )

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
    )

    version_id: Mapped[int] = mapped_column(
        ForeignKey(
            "policy_versions.id",
            ondelete="CASCADE",
        ),
        nullable=False,
    )

    chunk_index: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    section_title: Mapped[str] = mapped_column(
        String(500),
        nullable=False,
    )

    content: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    content_hash: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    page_number: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    embedding: Mapped[list[float]] = mapped_column(
        VECTOR(768),
        nullable=False,
    )

    search_vector: Mapped[str] = mapped_column(
        TSVECTOR,
        Computed(
            """
            setweight(
                to_tsvector(
                    'english'::regconfig,
                    section_title
                ),
                'A'
            )
            ||
            setweight(
                to_tsvector(
                    'english'::regconfig,
                    content
                ),
                'B'
            )
            """,
            persisted=True,
        ),
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

class TicketDraft(Base):

    __tablename__ = "ticket_drafts"

    __table_args__ = (

        CheckConstraint(
            "category IN ('hr', 'it')",
            name="ck_ticket_drafts_category",
        ),

        CheckConstraint(
            "priority IN "
            "('low', 'medium', 'high', 'critical')",
            name="ck_ticket_drafts_priority",
        ),

        CheckConstraint(
            "status IN "
            "('pending', 'confirmed', 'cancelled')",
            name="ck_ticket_drafts_status",
        ),

        CheckConstraint(
            "expires_at > created_at",
            name="ck_ticket_drafts_expiry",
        ),

        CheckConstraint(
            "("
            "status = 'confirmed' "
            "AND confirmed_at IS NOT NULL"
            ") OR ("
            "status != 'confirmed' "
            "AND confirmed_at IS NULL"
            ")",
            name="ck_ticket_drafts_confirmation",
        ),

        Index(
            "ix_ticket_drafts_employee_status",
            "employee_id",
            "status",
        ),

        Index(
            "ix_ticket_drafts_expires_at",
            "expires_at",
        ),
    )

    draft_id: Mapped[str] = mapped_column(

        String(36),

        primary_key=True,
    )

    employee_id: Mapped[str] = mapped_column(

        ForeignKey(
            "employees.employee_id",
            ondelete="RESTRICT",
        ),

        nullable=False,
    )

    session_binding: Mapped[str] = mapped_column(

        String(64),

        nullable=False,
    )

    title: Mapped[str] = mapped_column(

        String(200),

        nullable=False,
    )

    description: Mapped[str] = mapped_column(

        String(2000),

        nullable=False,
    )

    category: Mapped[str] = mapped_column(

        String(10),

        nullable=False,
    )

    priority: Mapped[str] = mapped_column(

        String(20),

        nullable=False,

        server_default="medium",
    )

    status: Mapped[str] = mapped_column(

        String(20),

        nullable=False,

        server_default="pending",
    )

    created_at: Mapped[datetime] = mapped_column(

        DateTime(timezone=True),

        server_default=func.now(),

        nullable=False,
    )

    expires_at: Mapped[datetime] = mapped_column(

        DateTime(timezone=True),

        nullable=False,
    )

    confirmed_at: Mapped[datetime | None] = (
        mapped_column(

            DateTime(timezone=True),

            nullable=True,
        )
    )

class SupportTicket(Base):

    __tablename__ = "support_tickets"

    __table_args__ = (

        CheckConstraint(
            "status IN "
            "('open', 'in_progress', "
            "'resolved', 'closed')",
            name="ck_support_tickets_status",
        ),

        Index(
            "ix_support_tickets_status_created",
            "status",
            "created_at",
        ),
    )

    ticket_id: Mapped[str] = mapped_column(

        String(36),

        primary_key=True,
    )

    draft_id: Mapped[str] = mapped_column(

        ForeignKey(
            "ticket_drafts.draft_id",
            ondelete="RESTRICT",
        ),

        unique=True,

        nullable=False,
    )

    status: Mapped[str] = mapped_column(

        String(20),

        nullable=False,

        server_default="open",
    )

    created_at: Mapped[datetime] = mapped_column(

        DateTime(timezone=True),

        server_default=func.now(),

        nullable=False,
    )

    updated_at: Mapped[datetime] = mapped_column(

        DateTime(timezone=True),

        server_default=func.now(),

        onupdate=func.now(),

        nullable=False,
    )