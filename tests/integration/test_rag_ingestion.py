from concurrent.futures import ThreadPoolExecutor
from datetime import date
from uuid import uuid4

import pytest

from sqlalchemy import delete, select, text

from src.helpdesk.database.connection import SessionLocal

from src.helpdesk.database.models import (
    PolicyDocument,
    PolicyVersion,
    PolicyChunk,
)

from src.helpdesk.rag.documents import (
    PolicyMetadata,
    PolicySource,
    calculate_hash,
)

from src.helpdesk.rag.ingestion import (
    IngestionError,
    ingest_policy,
)


class FakeEmbeddings:
    """
    Deterministic embedding provider.

    No Google API requests are made.
    """

    model_name = "gemini-embedding-2"

    dimension = 768

    def __init__(
        self,
        fail_on_call: int | None = None,
    ) -> None:

        self.calls = 0

        self.fail_on_call = fail_on_call

    def embed_document(
        self,
        text: str,
        title: str,
    ) -> list[float]:

        self.calls += 1

        if self.calls == self.fail_on_call:
            raise RuntimeError(
                "Simulated embedding API failure."
            )

        digest = calculate_hash(
            f"{title}\n{text}"
        )

        values = [
            int(digest[index:index + 2], 16) / 255
            for index in range(0, 64, 2)
        ]

        return values * 24


@pytest.fixture
def policy_code():

    # Never execute these database-writing
    # tests against the main application DB.

    with SessionLocal() as session:

        database_name = session.scalar(
            text("SELECT current_database()")
        )

        if database_name != "helpdesk_test":
            pytest.fail(
                "RAG ingestion tests require "
                "the helpdesk_test database."
            )

    code = (
        f"TEST-{uuid4().hex.upper()}"
    )

    try:
        yield code

    finally:

        # Foreign-key cascades clean up
        # temporary versions and chunks.

        with SessionLocal() as session:

            with session.begin():

                session.execute(
                    delete(PolicyDocument).where(
                        PolicyDocument.policy_code
                        == code
                    )
                )


def make_source(
    code: str,
    version: int = 1,
    leave_days: int = 24,
    carry_forward: int = 10,
) -> PolicySource:

    raw_text = f"""
# Test Leave Policy

## 1. Leave entitlements

Employees receive {leave_days} annual leave days.

## 2. Leave approval

All leave applications require manager approval.

## 3. Carry-forward

Employees may carry forward a maximum of
{carry_forward} unused annual leave days.
""".strip()

    metadata = PolicyMetadata(
        policy_code=code,
        category="hr",
        title="Test Leave Policy",
        version_number=version,
        effective_date=date(2026, 1, 1),
        source_path="test_policy.md",
        required_permission="policy:read",
    )

    return PolicySource(
        metadata=metadata,
        raw_text=raw_text,
        content_hash=calculate_hash(
            raw_text
        ),
    )


def get_versions(
    code: str,
) -> list[tuple[int, str]]:

    with SessionLocal() as session:

        rows = session.execute(
            select(
                PolicyVersion.version_number,
                PolicyVersion.status,
            )
            .join(
                PolicyDocument,
                PolicyDocument.id
                == PolicyVersion.document_id,
            )
            .where(
                PolicyDocument.policy_code
                == code
            )
            .order_by(
                PolicyVersion.version_number
            )
        ).all()

        return [
            (row.version_number, row.status)
            for row in rows
        ]


def get_chunk_count(
    code: str,
) -> int:

    with SessionLocal() as session:

        chunks = session.scalars(
            select(PolicyChunk.id)
            .join(
                PolicyVersion,
                PolicyVersion.id
                == PolicyChunk.version_id,
            )
            .join(
                PolicyDocument,
                PolicyDocument.id
                == PolicyVersion.document_id,
            )
            .where(
                PolicyDocument.policy_code
                == code
            )
        ).all()

        return len(chunks)


def get_published_chunks(
    code: str,
) -> list[str]:

    with SessionLocal() as session:

        return list(
            session.scalars(
                select(PolicyChunk.content)
                .join(
                    PolicyVersion,
                    PolicyVersion.id
                    == PolicyChunk.version_id,
                )
                .join(
                    PolicyDocument,
                    PolicyDocument.id
                    == PolicyVersion.document_id,
                )
                .where(
                    PolicyDocument.policy_code
                    == code,

                    PolicyVersion.status
                    == "published",
                )
                .order_by(
                    PolicyChunk.chunk_index
                )
            ).all()
        )


def test_initial_policy_ingestion(
    policy_code,
):

    embeddings = FakeEmbeddings()

    source = make_source(policy_code)

    result = ingest_policy(
        source,
        embeddings,
    )

    assert result.status == "published"

    assert result.total_chunks == 3

    assert result.generated_embeddings == 3

    assert result.reused_embeddings == 0

    assert embeddings.calls == 3

    assert get_versions(policy_code) == [
        (1, "published"),
    ]

    assert get_chunk_count(policy_code) == 3


def test_idempotent_ingestion(
    policy_code,
):

    embeddings = FakeEmbeddings()

    source = make_source(policy_code)

    first = ingest_policy(
        source,
        embeddings,
    )

    second = ingest_policy(
        source,
        embeddings,
    )

    assert first.status == "published"

    assert second.status == "skipped"

    assert second.generated_embeddings == 0

    assert second.reused_embeddings == 0

    assert embeddings.calls == 3

    assert get_versions(policy_code) == [
        (1, "published"),
    ]

    assert get_chunk_count(policy_code) == 3


def test_modified_content_same_version_rejected(
    policy_code,
):

    embeddings = FakeEmbeddings()

    original = make_source(
        policy_code,
        version=1,
        leave_days=24,
    )

    ingest_policy(
        original,
        embeddings,
    )

    modified = make_source(
        policy_code,
        version=1,
        leave_days=28,
    )

    with pytest.raises(
        IngestionError,
        match="Increment the version number",
    ):

        ingest_policy(
            modified,
            embeddings,
        )

    assert embeddings.calls == 3

    assert get_versions(policy_code) == [
        (1, "published"),
    ]

    assert get_chunk_count(policy_code) == 3

    published = get_published_chunks(
        policy_code
    )

    assert "24 annual leave days" in published[0]


def test_incremental_embedding_reuse(
    policy_code,
):

    embeddings = FakeEmbeddings()

    version_one = make_source(
        policy_code,
        version=1,
        leave_days=24,
    )

    version_two = make_source(
        policy_code,
        version=2,
        leave_days=28,
    )

    first = ingest_policy(
        version_one,
        embeddings,
    )

    second = ingest_policy(
        version_two,
        embeddings,
    )

    assert first.generated_embeddings == 3

    assert second.status == "published"

    assert second.generated_embeddings == 1

    assert second.reused_embeddings == 2

    assert embeddings.calls == 4

    assert get_versions(policy_code) == [
        (1, "archived"),
        (2, "published"),
    ]

    assert get_chunk_count(policy_code) == 6

    published = get_published_chunks(
        policy_code
    )

    assert "28 annual leave days" in published[0]


def test_update_failure_preserves_published_version(
    policy_code,
):

    version_one = make_source(
        policy_code,
        version=1,
        leave_days=24,
        carry_forward=10,
    )

    ingest_policy(
        version_one,
        FakeEmbeddings(),
    )

    version_two = make_source(
        policy_code,
        version=2,
        leave_days=28,
        carry_forward=15,
    )

    # Fail after generating one new embedding.

    failing_embeddings = FakeEmbeddings(
        fail_on_call=2
    )

    with pytest.raises(
        RuntimeError,
        match="Simulated embedding API failure",
    ):

        ingest_policy(
            version_two,
            failing_embeddings,
        )

    assert failing_embeddings.calls == 2

    assert get_versions(policy_code) == [
        (1, "published"),
    ]

    assert get_chunk_count(policy_code) == 3

    published = get_published_chunks(
        policy_code
    )

    assert "24 annual leave days" in published[0]

    assert "10 unused annual leave days" in published[2]


def test_initial_ingestion_failure_rolls_back(
    policy_code,
):

    source = make_source(policy_code)

    failing_embeddings = FakeEmbeddings(
        fail_on_call=2
    )

    with pytest.raises(
        RuntimeError,
        match="Simulated embedding API failure",
    ):

        ingest_policy(
            source,
            failing_embeddings,
        )

    assert get_versions(policy_code) == []

    assert get_chunk_count(policy_code) == 0

    with SessionLocal() as session:

        document = session.scalar(
            select(PolicyDocument).where(
                PolicyDocument.policy_code
                == policy_code
            )
        )

        assert document is None


def test_invalid_embedding_dimension(
    policy_code,
):

    embeddings = FakeEmbeddings()

    embeddings.dimension = 128

    source = make_source(policy_code)

    with pytest.raises(
        IngestionError,
        match="768-dimensional",
    ):

        ingest_policy(
            source,
            embeddings,
        )

    assert embeddings.calls == 0

    assert get_versions(policy_code) == []


def test_archived_version_cannot_be_republished(
    policy_code,
):

    embeddings = FakeEmbeddings()

    version_one = make_source(
        policy_code,
        version=1,
    )

    version_two = make_source(
        policy_code,
        version=2,
        leave_days=28,
    )

    ingest_policy(
        version_one,
        embeddings,
    )

    ingest_policy(
        version_two,
        embeddings,
    )

    with pytest.raises(
        IngestionError,
        match="Existing version is not published",
    ):

        ingest_policy(
            version_one,
            embeddings,
        )

    assert get_versions(policy_code) == [
        (1, "archived"),
        (2, "published"),
    ]

    assert embeddings.calls == 4


def test_generated_full_text_search(
    policy_code,
):

    source = make_source(policy_code)

    ingest_policy(
        source,
        FakeEmbeddings(),
    )

    with SessionLocal() as session:

        results = session.execute(
            text(
                """
                SELECT c.section_title
                FROM policy_chunks c

                JOIN policy_versions v
                    ON v.id = c.version_id

                JOIN policy_documents d
                    ON d.id = v.document_id

                WHERE d.policy_code = :code

                AND v.status = 'published'

                AND c.search_vector @@
                    plainto_tsquery(
                        'english',
                        'carry forward'
                    )
                """
            ),
            {"code": policy_code},
        ).scalars().all()

    assert len(results) == 1

    assert "Carry-forward" in results[0]


def test_concurrent_ingestion(
    policy_code,
):

    source = make_source(policy_code)

    first_provider = FakeEmbeddings()

    second_provider = FakeEmbeddings()

    with ThreadPoolExecutor(
        max_workers=2
    ) as executor:

        first_future = executor.submit(
            ingest_policy,
            source,
            first_provider,
        )

        second_future = executor.submit(
            ingest_policy,
            source,
            second_provider,
        )

        first = first_future.result(
            timeout=30
        )

        second = second_future.result(
            timeout=30
        )

    assert sorted(
        [first.status, second.status]
    ) == [
        "published",
        "skipped",
    ]

    assert (
        first_provider.calls
        + second_provider.calls
    ) == 3

    assert get_versions(policy_code) == [
        (1, "published"),
    ]

    assert get_chunk_count(policy_code) == 3



# ==================================================
# POLICY SECURITY INTEGRATION TESTS
# ==================================================

from dataclasses import replace

from sqlalchemy import update

from src.helpdesk.database.models import (
    Employee,
    Department,
    Role,
    EmployeeRole,
    AuthSession,
    AuditLog,
)

from src.helpdesk.security.passwords import hash_password

from src.helpdesk.security.sessions import (
    login_employee,
    logout_employee,
)

from src.helpdesk.security.authorization import (
    AuthorizationError,
)

from src.helpdesk.security.tokens import TokenError

from src.helpdesk.rag.retriever import retrieve_policies

from src.helpdesk.rag.policy_access import (
    PolicyEvidenceAccessError,
    revalidate_policy_chunks,
)


POLICY_TEST_PASSWORD = "Fictional-Policy-Test-2026!"


@pytest.fixture
def policy_employee(policy_code):

    employee_id = f"T{uuid4().hex[:12]}".upper()

    with SessionLocal.begin() as session:

        department_id = session.scalar(
            select(Department.id).limit(1)
        )

        role_id = session.scalar(
            select(Role.id).where(
                Role.name == "employee"
            )
        )

        assert department_id is not None
        assert role_id is not None

        session.add(
            Employee(
                employee_id=employee_id,
                full_name="Policy Security Test Employee",
                department_id=department_id,
                password_hash=hash_password(
                    POLICY_TEST_PASSWORD
                ),
                is_active=True,
            )
        )

        session.flush()

        session.add(
            EmployeeRole(
                employee_id=employee_id,
                role_id=role_id,
            )
        )

    try:

        token = login_employee(
            employee_id,
            POLICY_TEST_PASSWORD,
        )

        yield employee_id, token

    finally:

        with SessionLocal.begin() as session:

            session.execute(
                delete(AuditLog).where(
                    AuditLog.actor_employee_id == employee_id
                )
            )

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


def retrieve_test_policy(token, policy_code):

    results = retrieve_policies(
        access_token=token,
        question="annual leave carry forward approval",
        embeddings=FakeEmbeddings(),
        mode="sparse",
        top_k=50,
        candidate_k=50,
        category="hr",
    )

    chunks = [
        chunk
        for chunk in results
        if chunk.policy_code == policy_code
    ]

    assert chunks, "Expected test policy evidence."

    return chunks


@pytest.fixture
def authorized_policy_evidence(
    policy_code,
    policy_employee,
):

    employee_id, token = policy_employee

    ingest_policy(
        make_source(policy_code),
        FakeEmbeddings(),
    )

    chunks = retrieve_test_policy(
        token,
        policy_code,
    )

    return employee_id, token, chunks


def update_test_policy(
    policy_code,
    **changes,
):

    document_id = (
        select(PolicyDocument.id)
        .where(
            PolicyDocument.policy_code == policy_code
        )
        .scalar_subquery()
    )

    with SessionLocal.begin() as session:

        session.execute(
            update(PolicyVersion)
            .where(
                PolicyVersion.document_id == document_id,
                PolicyVersion.status == "published",
            )
            .values(**changes)
        )


# Test 1: Published evidence is authorized.

def test_policy_revalidation_allows_published_evidence(
    authorized_policy_evidence,
):

    _, token, chunks = authorized_policy_evidence

    revalidate_policy_chunks(token, chunks)

    assert all(
        chunk.version_number == 1
        for chunk in chunks
    )


# Test 2: Document permission changes.

def test_policy_revalidation_blocks_restricted_document(
    policy_code,
    authorized_policy_evidence,
):

    _, token, chunks = authorized_policy_evidence

    revalidate_policy_chunks(token, chunks)

    update_test_policy(
        policy_code,
        required_permission="leave:read:any",
    )

    with pytest.raises(PolicyEvidenceAccessError):

        revalidate_policy_chunks(token, chunks)


# Test 3: Archived versions are rejected.

def test_policy_revalidation_blocks_archived_version(
    policy_code,
    authorized_policy_evidence,
):

    _, token, old_chunks = authorized_policy_evidence

    revalidate_policy_chunks(token, old_chunks)

    ingest_policy(
        make_source(
            code=policy_code,
            version=2,
            carry_forward=15,
        ),
        FakeEmbeddings(),
    )

    assert get_versions(policy_code) == [
        (1, "archived"),
        (2, "published"),
    ]

    with pytest.raises(PolicyEvidenceAccessError):

        revalidate_policy_chunks(token, old_chunks)

    latest_chunks = retrieve_test_policy(
        token,
        policy_code,
    )

    assert all(
        chunk.version_number == 2
        for chunk in latest_chunks
    )

    revalidate_policy_chunks(token, latest_chunks)


# Test 4: Future effective date.

def test_policy_revalidation_blocks_future_policy(
    policy_code,
    authorized_policy_evidence,
):

    _, token, chunks = authorized_policy_evidence

    revalidate_policy_chunks(token, chunks)

    update_test_policy(
        policy_code,
        effective_date=date(2099, 1, 1),
    )

    with pytest.raises(PolicyEvidenceAccessError):

        revalidate_policy_chunks(token, chunks)


# Test 5: Employee session is revoked.

def test_policy_revalidation_blocks_revoked_session(
    authorized_policy_evidence,
):

    _, token, chunks = authorized_policy_evidence

    revalidate_policy_chunks(token, chunks)

    logout_employee(token)

    with pytest.raises(
        (TokenError, AuthorizationError)
    ):

        revalidate_policy_chunks(token, chunks)


# Test 6: Roles are removed after retrieval.

def test_policy_revalidation_blocks_removed_roles(
    authorized_policy_evidence,
):

    employee_id, token, chunks = authorized_policy_evidence

    revalidate_policy_chunks(token, chunks)

    with SessionLocal.begin() as session:

        session.execute(
            delete(EmployeeRole).where(
                EmployeeRole.employee_id == employee_id
            )
        )

    with pytest.raises(AuthorizationError):

        revalidate_policy_chunks(token, chunks)


# Tests 7 and 8: Tampered evidence.

@pytest.mark.parametrize(
    "changes",
    [
        {
            "content": (
                "Employees may carry forward "
                "100 annual leave days."
            )
        },
        {
            "version_number": 999
        },
    ],
)
def test_policy_revalidation_blocks_tampered_evidence(
    authorized_policy_evidence,
    changes,
):

    _, token, chunks = authorized_policy_evidence

    revalidate_policy_chunks(token, chunks)

    tampered_chunks = [
        replace(chunks[0], **changes),
        *chunks[1:],
    ]

    with pytest.raises(PolicyEvidenceAccessError):

        revalidate_policy_chunks(token, tampered_chunks)

