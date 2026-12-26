
from unittest.mock import Mock

import pytest

from src.helpdesk.rag.retriever import (
    RetrievedChunk,
)

from src.helpdesk.rag.reranker import (
    RankedEvidence,
    RerankResult,
)

from src.helpdesk.rag.answer_generator import (
    generate_grounded_answer,
)


CITATION_ID = "HR-LEAVE:v1:c1"

SOURCE = (
    "Employees may carry forward a maximum "
    "of 10 unused annual leave days."
)

QUESTION = "How many leave days can I carry forward?"


@pytest.fixture
def evidence():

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

    ranked = RankedEvidence(
        chunk=chunk,
        relevance=3,
        evidence_quote=SOURCE,
    )

    return RerankResult(
        answerable=True,
        ranked=[ranked],
        selected=[ranked],
        status="supported",
    )


def make_model(response):

    model = Mock()

    model.with_structured_output.return_value.invoke\
        .return_value = response

    return model


@pytest.fixture
def valid_draft():

    return {
        "claims": [
            {
                "text": SOURCE,
                "citation_ids": [CITATION_ID],
            }
        ]
    }


@pytest.fixture
def valid_verification():

    return {
        "verdicts": [
            {
                "claim_index": 0,
                "supported": True,
            },
        ],
        "answers_question": True,
    }


def test_valid_grounded_answer(
    evidence,
    valid_draft,
    valid_verification,
):

    result = generate_grounded_answer(
        QUESTION,
        evidence,
        make_model(valid_draft),
        make_model(valid_verification),
    )

    assert result.status == "supported"
    assert result.answerable is True
    assert len(result.claims) == 1
    assert SOURCE in result.answer
    assert CITATION_ID in result.answer


@pytest.mark.parametrize(
    "citation_ids",
    [
        [],
        ["FAKE:v1:c999"],
        [CITATION_ID, CITATION_ID],
    ],
)
def test_invalid_citations_rejected(
    evidence,
    valid_draft,
    citation_ids,
):

    valid_draft["claims"][0][
        "citation_ids"
    ] = citation_ids

    verification_model = Mock()

    result = generate_grounded_answer(
        QUESTION,
        evidence,
        make_model(valid_draft),
        verification_model,
    )

    assert result.status == "validation_failed"
    assert result.claims == ()

    verification_model.with_structured_output\
        .assert_not_called()


def test_hallucinated_claim_rejected(
    evidence,
    valid_draft,
    valid_verification,
):

    valid_draft["claims"][0]["text"] = (
        "Employees can carry forward 100 leave days."
    )

    valid_verification["verdicts"][0][
        "supported"
    ] = False

    result = generate_grounded_answer(
        QUESTION,
        evidence,
        make_model(valid_draft),
        make_model(valid_verification),
    )

    assert result.status == "validation_failed"
    assert result.claims == ()
    assert "100 leave days" not in result.answer


@pytest.mark.parametrize(
    "verdicts",
    [
        [],
        [
            {
                "claim_index": 999,
                "supported": True,
            }
        ],
        [
            {
                "claim_index": 0,
                "supported": True,
            },
            {
                "claim_index": 0,
                "supported": True,
            },
        ],
    ],
)
def test_invalid_verification_rejected(
    evidence,
    valid_draft,
    valid_verification,
    verdicts,
):

    valid_verification["verdicts"] = verdicts

    result = generate_grounded_answer(
        QUESTION,
        evidence,
        make_model(valid_draft),
        make_model(valid_verification),
    )

    assert result.status == "validation_failed"
    assert result.claims == ()


def test_incomplete_answer_rejected(
    evidence,
    valid_draft,
    valid_verification,
):

    valid_verification["answers_question"] = False

    result = generate_grounded_answer(
        QUESTION,
        evidence,
        make_model(valid_draft),
        make_model(valid_verification),
    )

    assert result.status == "validation_failed"


def test_empty_draft(
    evidence,
):

    verification_model = Mock()

    result = generate_grounded_answer(
        QUESTION,
        evidence,
        make_model({"claims": []}),
        verification_model,
    )

    assert result.status == "insufficient_evidence"

    verification_model.with_structured_output\
        .assert_not_called()


@pytest.mark.parametrize(
    "status",
    [
        "insufficient_evidence",
        "model_error",
        "validation_failed",
    ],
)
def test_failed_reranking_skips_generation(
    status,
):

    rerank_result = RerankResult(
        answerable=False,
        ranked=[],
        selected=[],
        status=status,
    )

    generation_model = Mock()
    verification_model = Mock()

    result = generate_grounded_answer(
        QUESTION,
        rerank_result,
        generation_model,
        verification_model,
    )

    assert result.status == status
    assert result.claims == ()

    generation_model.with_structured_output\
        .assert_not_called()

    verification_model.with_structured_output\
        .assert_not_called()


def test_generation_api_failure(evidence):

    model = Mock()

    model.with_structured_output.return_value.invoke\
        .side_effect = TimeoutError()

    result = generate_grounded_answer(
        QUESTION,
        evidence,
        model,
        Mock(),
    )

    assert result.status == "model_error"
    assert result.claims == ()


def test_verification_api_failure(
    evidence,
    valid_draft,
):

    verification_model = Mock()

    verification_model.with_structured_output\
        .return_value.invoke.side_effect = TimeoutError()

    result = generate_grounded_answer(
        QUESTION,
        evidence,
        make_model(valid_draft),
        verification_model,
    )

    assert result.status == "model_error"
    assert result.claims == ()


def test_empty_claim_rejected(
    evidence,
    valid_draft,
):

    valid_draft["claims"][0]["text"] = "   "

    result = generate_grounded_answer(
        QUESTION,
        evidence,
        make_model(valid_draft),
        Mock(),
    )

    assert result.status == "validation_failed"


def test_multiple_claims(
    evidence,
):

    draft = {
        "claims": [
            {
                "text": "Unused annual leave can be carried forward.",
                "citation_ids": [CITATION_ID],
            },
            {
                "text": "The maximum carry-forward is 10 days.",
                "citation_ids": [CITATION_ID],
            },
        ]
    }

    verification = {
        "verdicts": [
            {
                "claim_index": 0,
                "supported": True,
            },
            {
                "claim_index": 1,
                "supported": True,
            },
        ],
        "answers_question": True,
    }

    result = generate_grounded_answer(
        QUESTION,
        evidence,
        make_model(draft),
        make_model(verification),
    )

    assert result.status == "supported"
    assert len(result.claims) == 2
    assert "10 days" in result.answer
