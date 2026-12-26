
from unittest.mock import MagicMock, Mock

import pytest

from src.helpdesk.rag import policy_access

from src.helpdesk.rag.policy_access import (
    PolicyEvidenceAccessError,
    revalidate_policy_chunks,
)

from src.helpdesk.rag.retriever import (
    RetrievedChunk,
)


@pytest.fixture
def chunk():

    return RetrievedChunk(
        chunk_id=1,
        policy_code="HR-LEAVE",
        policy_title="Annual Leave Policy",
        category="hr",
        version_number=1,
        section_title="Carry-forward",
        source_path="policies/annual_leave.md",
        content="Maximum carry-forward is 10 days.",
        dense_rank=1,
        sparse_rank=1,
        dense_score=0.85,
        sparse_score=0.75,
        rrf_score=0.032,
    )


@pytest.fixture
def database_row(chunk):

    return {
        "chunk_id": chunk.chunk_id,
        "policy_code": chunk.policy_code,
        "policy_title": chunk.policy_title,
        "category": chunk.category,
        "version_number": chunk.version_number,
        "section_title": chunk.section_title,
        "source_path": chunk.source_path,
        "content": chunk.content,
    }


@pytest.fixture
def dependencies(
    monkeypatch,
    database_row,
):

    authorize = Mock()

    verify = Mock(
        return_value={
            "sub": "E102",
            "jti": "test-session-id",
            "exp": 9999999999,
        }
    )

    session_factory = MagicMock()

    session = (
        session_factory.return_value
        .__enter__.return_value
    )

    query = session.execute

    query.return_value.mappings.return_value\
        .all.return_value = [database_row]

    monkeypatch.setattr(
        policy_access,
        "authorize_policy_read",
        authorize,
    )

    monkeypatch.setattr(
        policy_access,
        "verify_access_token",
        verify,
    )

    monkeypatch.setattr(
        policy_access,
        "SessionLocal",
        session_factory,
    )

    return authorize, verify, session_factory, query


def test_current_authorized_evidence(
    chunk,
    dependencies,
):

    authorize, verify, _, query = dependencies

    revalidate_policy_chunks(
        "test-token",
        [chunk],
    )

    authorize.assert_called_once_with(
        "test-token"
    )

    verify.assert_called_once_with(
        "test-token"
    )

    query.assert_called_once()


def test_empty_evidence(
    dependencies,
):

    authorize, _, factory, _ = dependencies

    revalidate_policy_chunks(
        "test-token",
        [],
    )

    authorize.assert_called_once()

    factory.assert_not_called()


def test_duplicate_chunk_ids_rejected(
    chunk,
    dependencies,
):

    with pytest.raises(
        PolicyEvidenceAccessError
    ):

        revalidate_policy_chunks(
            "test-token",
            [chunk, chunk],
        )


def test_missing_or_unauthorized_chunk(
    chunk,
    dependencies,
):

    _, _, _, query = dependencies

    query.return_value.mappings.return_value\
        .all.return_value = []

    with pytest.raises(
        PolicyEvidenceAccessError
    ):

        revalidate_policy_chunks(
            "test-token",
            [chunk],
        )


@pytest.mark.parametrize(
    "field, changed_value",
    [
        ("policy_code", "FAKE-POLICY"),
        ("category", "it"),
        ("policy_title", "Changed policy"),
        ("version_number", 2),
        ("section_title", "Changed section"),
        ("source_path", "policies/changed.md"),
        (
            "content",
            "Maximum carry-forward is 100 days.",
        ),
    ],
)
def test_changed_evidence_rejected(
    chunk,
    database_row,
    dependencies,
    field,
    changed_value,
):

    database_row[field] = changed_value

    with pytest.raises(
        PolicyEvidenceAccessError
    ):

        revalidate_policy_chunks(
            "test-token",
            [chunk],
        )


def test_general_authorization_failure(
    chunk,
    dependencies,
):

    authorize, _, factory, _ = dependencies

    authorize.side_effect = PermissionError(
        "Simulated access denial"
    )

    with pytest.raises(PermissionError):

        revalidate_policy_chunks(
            "test-token",
            [chunk],
        )

    factory.assert_not_called()


def test_database_failure_is_not_ignored(
    chunk,
    dependencies,
):

    _, _, _, query = dependencies

    query.side_effect = RuntimeError(
        "Simulated database failure"
    )

    with pytest.raises(RuntimeError):

        revalidate_policy_chunks(
            "test-token",
            [chunk],
        )
