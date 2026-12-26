
from unittest.mock import Mock

import pytest

from src.helpdesk.rag import pipeline, resilience

from src.helpdesk.rag.retriever import (
    RetrievedChunk,
)

from src.helpdesk.rag.policy_access import (
    PolicyEvidenceAccessError,
)


QUESTION = "How many leave days can I carry forward?"

SOURCE = (
    "Employees may carry forward a maximum "
    "of 10 unused annual leave days."
)

CITATION_ID = "HR-LEAVE:v1:c1"


class TemporaryProviderError(RuntimeError):

    status_code = 503


def make_model(response):

    model = Mock()

    model.with_structured_output.return_value.invoke\
        .return_value = response

    return model


@pytest.fixture
def dependencies(monkeypatch):

    chunk = RetrievedChunk(
        chunk_id=1,
        policy_code="HR-LEAVE",
        policy_title="Annual Leave Policy",
        category="hr",
        version_number=1,
        section_title="4.2 Carry-forward",
        source_path="policies/annual_leave.md",
        content=SOURCE,
        dense_rank=1,
        sparse_rank=1,
        dense_score=0.85,
        sparse_score=0.75,
        rrf_score=0.032,
    )

    retrieve = Mock(
        return_value=[chunk]
    )

    authorize = Mock()

    monkeypatch.setattr(
        pipeline,
        "retrieve_policies",
        retrieve,
    )

    monkeypatch.setattr(
        pipeline,
        "revalidate_policy_chunks",
        authorize,
    )

    monkeypatch.setattr(
        resilience.time,
        "sleep",
        Mock(),
    )

    rerank_model = make_model(
        {
            "assessments": [
                {
                    "citation_id": CITATION_ID,
                    "relevance": 3,
                    "evidence_quote": SOURCE,
                }
            ],
            "answerable": True,
            "supporting_ids": [CITATION_ID],
        }
    )

    generation_model = make_model(
        {
            "claims": [
                {
                    "text": SOURCE,
                    "citation_ids": [CITATION_ID],
                }
            ]
        }
    )

    verification_model = make_model(
        {
            "verdicts": [
                {
                    "claim_index": 0,
                    "supported": True,
                }
            ],
            "answers_question": True,
        }
    )

    return {
        "retrieve": retrieve,
        "authorize": authorize,
        "rerank_model": rerank_model,
        "generation_model": generation_model,
        "verification_model": verification_model,
    }


def execute(dependencies):

    return pipeline.ask_policy_question(
        access_token="test-token",
        question=QUESTION,
        embeddings=Mock(),
        rerank_model=dependencies["rerank_model"],
        generation_model=dependencies["generation_model"],
        verification_model=dependencies["verification_model"],
    )


def test_complete_rag_pipeline(dependencies):

    result = execute(dependencies)

    assert result.status == "supported"
    assert result.answerable is True
    assert SOURCE in result.answer
    assert len(result.citations) == 1

    assert (
        result.citations[0].citation_id
        == CITATION_ID
    )

    assert result.metrics.retrieved_count == 1
    assert result.metrics.selected_count == 1

    assert dependencies["authorize"].call_count == 4


def test_no_retrieval_results(dependencies):

    dependencies["retrieve"].return_value = []

    result = execute(dependencies)

    assert result.status == "insufficient_evidence"
    assert result.citations == ()

    dependencies["rerank_model"]\
        .with_structured_output.assert_not_called()

    dependencies["generation_model"]\
        .with_structured_output.assert_not_called()


@pytest.mark.parametrize(
    "denial_point",
    [1, 2, 3, 4],
)
def test_authorization_failure_blocks_release(
    dependencies,
    denial_point,
):

    dependencies["authorize"].side_effect = [
        *([None] * (denial_point - 1)),
        PolicyEvidenceAccessError(
            "Simulated access revocation"
        ),
    ]

    result = execute(dependencies)

    assert result.status == "access_denied"
    assert result.answerable is False
    assert result.citations == ()
    assert SOURCE not in result.answer

    assert (
        dependencies["authorize"].call_count
        == denial_point
    )

    if denial_point == 1:

        dependencies["rerank_model"]\
            .with_structured_output.assert_not_called()

    if denial_point <= 2:

        dependencies["generation_model"]\
            .with_structured_output.assert_not_called()

    if denial_point <= 3:

        dependencies["verification_model"]\
            .with_structured_output.assert_not_called()


def test_reranking_model_failure(dependencies):

    dependencies["rerank_model"]\
        .with_structured_output.return_value\
        .invoke.side_effect = RuntimeError(
            "Simulated provider error"
        )

    result = execute(dependencies)

    assert result.status == "model_error"
    assert result.citations == ()

    dependencies["generation_model"]\
        .with_structured_output.assert_not_called()


def test_unanswerable_policy_question(dependencies):

    dependencies["rerank_model"]\
        .with_structured_output.return_value\
        .invoke.return_value = {
            "assessments": [
                {
                    "citation_id": CITATION_ID,
                    "relevance": 0,
                    "evidence_quote": "",
                }
            ],
            "answerable": False,
            "supporting_ids": [],
        }

    result = execute(dependencies)

    assert result.status == "insufficient_evidence"
    assert result.citations == ()

    dependencies["generation_model"]\
        .with_structured_output.assert_not_called()


def test_access_revoked_before_retry(dependencies):

    invoke = (
        dependencies["rerank_model"]
        .with_structured_output.return_value.invoke
    )

    invoke.side_effect = TemporaryProviderError()

    dependencies["authorize"].side_effect = [
        None,
        PolicyEvidenceAccessError(
            "Access revoked before retry"
        ),
    ]

    result = execute(dependencies)

    assert result.status == "access_denied"
    assert result.citations == ()

    # The second provider request must not run.
    assert invoke.call_count == 1
