from types import SimpleNamespace

import pytest

from src.helpdesk.rag.extractive_fallback import (
    extract_policy_evidence,
)


QUESTION = (
    "Can I transfer unused vacation days to next year?"
)


@pytest.fixture
def passage():

    return SimpleNamespace(

        policy_code="HR-LEAVE",

        section_title=(

            "Annual Leave Policy > 4.2 Carry-forward"
        ),

        citation_id="HR-LEAVE:v1:c4",

        content=(

            "Employees may carry forward a maximum "

            "of 10 unused annual leave days into "

            "the next calendar year."
        ),
    )


@pytest.fixture(autouse=True)
def enable_fallback(monkeypatch):

    monkeypatch.setenv(

        "RAG_EXTRACTIVE_FALLBACK_ENABLED",

        "true",
    )


def test_known_policy_fallback(passage):

    result = extract_policy_evidence(

        QUESTION,

        [passage],
    )

    assert result is not None

    assert passage.content in result.answer

    assert "[HR-LEAVE:v1:c4]" in result.answer

    assert result.chunk is passage


def test_policy_value_is_not_hardcoded(passage):

    passage.content = (

        "Employees may carry forward a maximum "

        "of 8 unused annual leave days."
    )

    result = extract_policy_evidence(

        QUESTION,

        [passage],
    )

    assert result is not None

    assert "8 unused annual leave days" in result.answer

    assert "10 unused annual leave days" not in result.answer


def test_unknown_question_abstains(passage):

    result = extract_policy_evidence(

        "What is the overseas relocation allowance?",

        [passage],
    )

    assert result is None


def test_personal_record_question_abstains(passage):

    result = extract_policy_evidence(

        "How many annual leave days do I have remaining?",

        [passage],
    )

    assert result is None


def test_empty_candidates():

    assert extract_policy_evidence(

        QUESTION,

        [],

    ) is None


def test_wrong_policy_rejected(passage):

    passage.policy_code = "HR-WFH"

    assert extract_policy_evidence(

        QUESTION,

        [passage],

    ) is None


def test_wrong_section_rejected(passage):

    passage.section_title = (

        "Annual Leave Policy > 1. Eligibility"
    )

    assert extract_policy_evidence(

        QUESTION,

        [passage],

    ) is None


def test_ambiguous_sections_rejected(passage):

    second = SimpleNamespace(

        **vars(passage)
    )

    second.citation_id = "HR-LEAVE:v2:c4"

    assert extract_policy_evidence(

        QUESTION,

        [passage, second],

    ) is None


def test_empty_content_rejected(passage):

    passage.content = ""

    assert extract_policy_evidence(

        QUESTION,

        [passage],

    ) is None


def test_missing_citation_rejected(passage):

    passage.citation_id = ""

    assert extract_policy_evidence(

        QUESTION,

        [passage],

    ) is None


def test_sensitive_content_rejected(passage):

    passage.content = (

        "Employee email is employee@example.com."
    )

    assert extract_policy_evidence(

        QUESTION,

        [passage],

    ) is None


def test_disabled_fallback(
    passage,
    monkeypatch,
):

    monkeypatch.setenv(

        "RAG_EXTRACTIVE_FALLBACK_ENABLED",

        "false",
    )

    assert extract_policy_evidence(

        QUESTION,

        [passage],

    ) is None