
from unittest.mock import Mock

import pytest

from src.helpdesk.rag.retriever import (
    RetrievedChunk,
)

from src.helpdesk.rag.reranker import (
    EvidenceValidationError,
    RerankAssessment,
    rerank_candidates,
    validate_assessment,
)


LEAVE_QUOTE = (
    "Employees may carry forward a maximum "
    "of 10 unused annual leave days into "
    "the next calendar year."
)

WFH_QUOTE = (
    "Employees must use company-approved "
    "devices and enable MFA."
)

VPN_QUOTE = (
    "Install the company-approved VPN client "
    "through the IT self-service portal."
)

LEAVE_ID = "HR-LEAVE:v1:c1"
WFH_ID = "HR-WFH:v1:c2"
VPN_ID = "IT-VPN:v1:c3"


# --------------------------------------------------
# Test data
# --------------------------------------------------

def make_chunk(
    chunk_id: int,
    policy_code: str,
    policy_title: str,
    section_title: str,
    content: str,
    rrf_score: float = 0.03,
) -> RetrievedChunk:

    return RetrievedChunk(
        chunk_id=chunk_id,
        policy_code=policy_code,
        policy_title=policy_title,
        category=(
            "hr"
            if policy_code.startswith("HR")
            else "it"
        ),
        version_number=1,
        section_title=section_title,
        source_path=f"policies/{policy_code}.md",
        content=content,
        dense_rank=1,
        sparse_rank=1,
        dense_score=0.85,
        sparse_score=0.75,
        rrf_score=rrf_score,
    )


@pytest.fixture
def candidates():

    return [
        make_chunk(
            chunk_id=1,
            policy_code="HR-LEAVE",
            policy_title="Annual Leave Policy",
            section_title="4.2 Carry-forward",
            content=LEAVE_QUOTE,
            rrf_score=0.032,
        ),
        make_chunk(
            chunk_id=2,
            policy_code="HR-WFH",
            policy_title="Remote Work Policy",
            section_title="4. Security requirements",
            content=WFH_QUOTE,
            rrf_score=0.028,
        ),
        make_chunk(
            chunk_id=3,
            policy_code="IT-VPN",
            policy_title="IT Access and VPN Policy",
            section_title="2. VPN access",
            content=VPN_QUOTE,
            rrf_score=0.025,
        ),
    ]


@pytest.fixture
def valid_response():

    return {
        "assessments": [
            {
                "citation_id": LEAVE_ID,
                "relevance": 3,
                "evidence_quote": LEAVE_QUOTE,
            },
            {
                "citation_id": WFH_ID,
                "relevance": 0,
                "evidence_quote": "",
            },
            {
                "citation_id": VPN_ID,
                "relevance": 0,
                "evidence_quote": "",
            },
        ],
        "answerable": True,
        "supporting_ids": [LEAVE_ID],
    }


def make_model(response):

    model = Mock()

    structured_model = (
        model.with_structured_output.return_value
    )

    structured_model.invoke.return_value = response

    return model


# --------------------------------------------------
# Successful evidence selection
# --------------------------------------------------

def test_valid_evidence_accepted(
    candidates,
    valid_response,
):

    model = make_model(valid_response)

    result = rerank_candidates(
        question="Can I carry forward unused leave?",
        candidates=candidates,
        model=model,
    )

    assert result.answerable is True
    assert result.status == "supported"
    assert len(result.selected) == 1
    assert len(result.ranked) == 3

    selected = result.selected[0]

    assert selected.chunk.citation_id == LEAVE_ID
    assert selected.relevance == 3
    assert selected.evidence_quote == LEAVE_QUOTE

    model.with_structured_output.assert_called_once()

    model.with_structured_output.return_value.invoke\
        .assert_called_once()


def test_multiple_document_evidence(candidates):

    response = {
        "assessments": [
            {
                "citation_id": LEAVE_ID,
                "relevance": 0,
                "evidence_quote": "",
            },
            {
                "citation_id": WFH_ID,
                "relevance": 3,
                "evidence_quote": WFH_QUOTE,
            },
            {
                "citation_id": VPN_ID,
                "relevance": 3,
                "evidence_quote": VPN_QUOTE,
            },
        ],
        "answerable": True,
        "supporting_ids": [
            VPN_ID,
            WFH_ID,
        ],
    }

    result = rerank_candidates(
        question=(
            "What are remote working security "
            "requirements and how do I access VPN?"
        ),
        candidates=candidates,
        model=make_model(response),
    )

    assert result.answerable is True
    assert result.status == "supported"
    assert len(result.selected) == 2

    assert {
        item.chunk.citation_id
        for item in result.selected
    } == {WFH_ID, VPN_ID}

    # Equal relevance scores are resolved using RRF.
    assert result.selected[0].chunk.citation_id == WFH_ID


def test_unanswerable_question(candidates):

    response = {
        "assessments": [
            {
                "citation_id": candidate.citation_id,
                "relevance": 0,
                "evidence_quote": "",
            }
            for candidate in candidates
        ],
        "answerable": False,
        "supporting_ids": [],
    }

    result = rerank_candidates(
        question="What is the overseas relocation allowance?",
        candidates=candidates,
        model=make_model(response),
    )

    assert result.answerable is False
    assert result.status == "insufficient_evidence"
    assert result.selected == []
    assert len(result.ranked) == 3


def test_whitespace_normalization(
    candidates,
    valid_response,
):

    valid_response["assessments"][0][
        "evidence_quote"
    ] = LEAVE_QUOTE.replace(
        "10 unused",
        "10\n  unused",
    )

    result = rerank_candidates(
        question="Can I carry forward leave?",
        candidates=candidates,
        model=make_model(valid_response),
    )

    assert result.status == "supported"

    assert (
        result.selected[0].evidence_quote
        == LEAVE_QUOTE
    )


def test_ranking_prioritizes_relevance(
    candidates,
    valid_response,
):

    valid_response["assessments"] = [
        {
            "citation_id": LEAVE_ID,
            "relevance": 0,
            "evidence_quote": "",
        },
        {
            "citation_id": WFH_ID,
            "relevance": 2,
            "evidence_quote": WFH_QUOTE,
        },
        {
            "citation_id": VPN_ID,
            "relevance": 3,
            "evidence_quote": VPN_QUOTE,
        },
    ]

    valid_response["supporting_ids"] = [
        WFH_ID,
        VPN_ID,
    ]

    result = rerank_candidates(
        question="How do I access VPN securely?",
        candidates=candidates,
        model=make_model(valid_response),
    )

    assert result.status == "supported"

    assert [
        item.chunk.citation_id
        for item in result.ranked
    ] == [
        VPN_ID,
        WFH_ID,
        LEAVE_ID,
    ]


# --------------------------------------------------
# Security and evidence validation
# --------------------------------------------------

@pytest.mark.parametrize(
    "case",
    [
        "unknown_citation",
        "fabricated_quote",
        "duplicate_assessment",
        "missing_assessment",
        "irrelevant_support",
        "empty_supporting_quote",
        "quote_on_low_relevance",
        "duplicate_supporting_ids",
        "unknown_supporting_id",
        "unanswerable_with_support",
        "answerable_without_support",
    ],
)
def test_invalid_evidence_rejected(
    candidates,
    valid_response,
    case,
):

    if case == "unknown_citation":

        valid_response["assessments"][0][
            "citation_id"
        ] = "FAKE:v1:c999"

    elif case == "fabricated_quote":

        valid_response["assessments"][0][
            "evidence_quote"
        ] = (
            "Employees can carry forward "
            "100 annual leave days."
        )

    elif case == "duplicate_assessment":

        valid_response["assessments"].append(
            valid_response["assessments"][0].copy()
        )

    elif case == "missing_assessment":

        valid_response["assessments"].pop()

    elif case == "irrelevant_support":

        valid_response["supporting_ids"] = [
            WFH_ID
        ]

    elif case == "empty_supporting_quote":

        valid_response["assessments"][0][
            "evidence_quote"
        ] = ""

    elif case == "quote_on_low_relevance":

        valid_response["assessments"][1][
            "evidence_quote"
        ] = WFH_QUOTE

    elif case == "duplicate_supporting_ids":

        valid_response["supporting_ids"] = [
            LEAVE_ID,
            LEAVE_ID,
        ]

    elif case == "unknown_supporting_id":

        valid_response["supporting_ids"] = [
            "FAKE:v1:c999"
        ]

    elif case == "unanswerable_with_support":

        valid_response["answerable"] = False

    elif case == "answerable_without_support":

        valid_response["supporting_ids"] = []

    result = rerank_candidates(
        question="Can I carry forward leave?",
        candidates=candidates,
        model=make_model(valid_response),
    )

    assert result.answerable is False
    assert result.status == "validation_failed"
    assert result.selected == []
    assert result.ranked == []


def test_duplicate_candidate_ids(
    candidates,
    valid_response,
):

    duplicate_candidates = [
        *candidates,
        candidates[0],
    ]

    assessment = RerankAssessment.model_validate(
        valid_response
    )

    with pytest.raises(
        EvidenceValidationError,
        match="Duplicate candidate citation IDs",
    ):
        validate_assessment(
            duplicate_candidates,
            assessment,
        )


def test_too_many_supporting_passages():

    chunks = [
        make_chunk(
            chunk_id=index,
            policy_code="HR-LEAVE",
            policy_title="Annual Leave Policy",
            section_title=f"Section {index}",
            content=LEAVE_QUOTE,
        )
        for index in range(1, 6)
    ]

    response = {
        "assessments": [
            {
                "citation_id": chunk.citation_id,
                "relevance": 3,
                "evidence_quote": LEAVE_QUOTE,
            }
            for chunk in chunks
        ],
        "answerable": True,
        "supporting_ids": [
            chunk.citation_id
            for chunk in chunks
        ],
    }

    result = rerank_candidates(
        question="Can I carry forward unused leave?",
        candidates=chunks,
        model=make_model(response),
    )

    assert result.answerable is False
    assert result.status == "validation_failed"
    assert result.selected == []


# --------------------------------------------------
# Model and infrastructure failures
# --------------------------------------------------

def test_invalid_model_response(candidates):

    model = make_model({
        "unexpected_field": "invalid response"
    })

    result = rerank_candidates(
        question="What is the leave policy?",
        candidates=candidates,
        model=model,
    )

    assert result.answerable is False
    assert result.status == "model_error"
    assert result.selected == []


def test_invalid_relevance_score(
    candidates,
    valid_response,
):

    valid_response["assessments"][0][
        "relevance"
    ] = 99

    result = rerank_candidates(
        question="What is the leave policy?",
        candidates=candidates,
        model=make_model(valid_response),
    )

    assert result.answerable is False
    assert result.status == "model_error"
    assert result.selected == []


def test_model_api_failure(candidates):

    model = Mock()

    model.with_structured_output.return_value.invoke\
        .side_effect = TimeoutError(
            "Simulated Gemini timeout"
        )

    result = rerank_candidates(
        question="What is the leave policy?",
        candidates=candidates,
        model=model,
    )

    assert result.answerable is False
    assert result.status == "model_error"
    assert result.selected == []


def test_empty_candidates_skips_model_call():

    model = Mock()

    result = rerank_candidates(
        question="What is the relocation allowance?",
        candidates=[],
        model=model,
    )

    assert result.answerable is False
    assert result.status == "insufficient_evidence"
    assert result.selected == []
    assert result.ranked == []

    model.with_structured_output.assert_not_called()
