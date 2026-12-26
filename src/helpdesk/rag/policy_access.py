
import logging

from sqlalchemy import bindparam, text

from src.helpdesk.database.connection import (
    SessionLocal,
)

from src.helpdesk.security.authorization import (
    authorize_policy_read,
)

from src.helpdesk.security.tokens import (
    verify_access_token,
)

from src.helpdesk.rag.retriever import (
    RetrievedChunk,
)


logger = logging.getLogger(__name__)


class PolicyEvidenceAccessError(RuntimeError):
    """
    Raised when retrieved policy evidence is no longer
    authorized, current, or consistent.
    """


MAX_REVALIDATION_CHUNKS = 50


REVALIDATE_POLICY_SQL = text(
    """
    WITH active_session AS (

        SELECT s.employee_id

        FROM auth_sessions s

        JOIN employees e
            ON e.employee_id = s.employee_id

        WHERE s.jti = :session_id

        AND s.employee_id = :employee_id

        AND s.revoked_at IS NULL

        AND s.expires_at > statement_timestamp()

        AND to_timestamp(
            CAST(:token_exp AS double precision)
        ) > statement_timestamp()

        AND e.is_active = TRUE

        AND e.password_hash IS NOT NULL
    ),

    allowed_permissions AS (

        SELECT DISTINCT rp.permission_code

        FROM employee_roles er

        JOIN role_permissions rp
            ON rp.role_id = er.role_id

        JOIN active_session auth
            ON auth.employee_id = er.employee_id
    )

    SELECT

        c.id AS chunk_id,

        d.policy_code,

        d.category,

        v.title AS policy_title,

        v.version_number,

        v.source_path,

        c.section_title,

        c.content

    FROM policy_chunks c

    JOIN policy_versions v
        ON v.id = c.version_id

    JOIN policy_documents d
        ON d.id = v.document_id

    WHERE c.id IN :chunk_ids

    AND v.status = 'published'

    AND v.effective_date <= CURRENT_DATE

    AND 'policy:read' IN (
        SELECT permission_code
        FROM allowed_permissions
    )

    AND v.required_permission IN (
        SELECT permission_code
        FROM allowed_permissions
    )
    """
).bindparams(
    bindparam(
        "chunk_ids",
        expanding=True,
    )
)


def reject_evidence(reason: str) -> None:

    logger.warning(
        "Policy evidence revalidation failed: reason=%s",
        reason,
    )

    raise PolicyEvidenceAccessError(
        "Policy evidence is unavailable, "
        "outdated, or no longer authorized."
    )


def revalidate_policy_chunks(
    access_token: str,
    chunks: list[RetrievedChunk],
) -> None:
    """
    Revalidate employee authorization and every
    requested policy chunk against PostgreSQL.

    This operation does not use an LLM or call
    the Gemini embedding API.
    """

    # Stage 1: Check general policy permission
    # using the existing authorization service.

    authorize_policy_read(
        access_token
    )

    if not chunks:
        return

    if len(chunks) > MAX_REVALIDATION_CHUNKS:

        reject_evidence(
            "chunk_limit_exceeded"
        )

    # Stage 2: Validate the requested chunk IDs.

    chunk_ids = [
        chunk.chunk_id
        for chunk in chunks
    ]

    if len(chunk_ids) != len(set(chunk_ids)):

        reject_evidence(
            "duplicate_chunk_ids"
        )

    if any(
        type(chunk_id) is not int
        or chunk_id <= 0
        for chunk_id in chunk_ids
    ):

        reject_evidence(
            "invalid_chunk_ids"
        )

    # Stage 3: Verify the signed session token.

    claims = verify_access_token(
        access_token
    )

    # Stage 4: Read currently authorized policy
    # evidence in a single database statement.

    with SessionLocal() as session:

        rows = session.execute(
            REVALIDATE_POLICY_SQL,
            {
                "employee_id": claims["sub"],
                "session_id": claims["jti"],
                "token_exp": claims["exp"],
                "chunk_ids": chunk_ids,
            },
        ).mappings().all()

    current_chunks = {
        row["chunk_id"]: row
        for row in rows
    }

    # Stage 5: Require every retrieved chunk
    # to remain authorized and published.

    if set(current_chunks) != set(chunk_ids):

        reject_evidence(
            "missing_or_unauthorized_evidence"
        )

    # Stage 6: Compare the original retrieved data
    # with its current authoritative source.

    fields = (
        "policy_code",
        "category",
        "policy_title",
        "version_number",
        "source_path",
        "section_title",
        "content",
    )

    for chunk in chunks:

        current = current_chunks[
            chunk.chunk_id
        ]

        for field in fields:

            if getattr(chunk, field) != current[field]:

                reject_evidence(
                    "source_content_or_metadata_changed"
                )
