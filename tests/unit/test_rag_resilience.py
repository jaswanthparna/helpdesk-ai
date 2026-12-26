
from unittest.mock import Mock

import pytest

from src.helpdesk.rag import resilience

from src.helpdesk.rag.reranker import (
    RerankResult,
)


def make_result(
    status,
    error_code=None,
):

    return RerankResult(
        answerable=(status == "supported"),
        ranked=[],
        selected=[],
        status=status,
        error_code=error_code,
    )


@pytest.fixture
def mock_dependencies(monkeypatch):

    mock_rerank = Mock()

    mock_sleep = Mock()

    monkeypatch.setattr(
        resilience,
        "rerank_candidates",
        mock_rerank,
    )

    monkeypatch.setattr(
        resilience.time,
        "sleep",
        mock_sleep,
    )

    return mock_rerank, mock_sleep


def execute():

    return resilience.rerank_with_retry(
        question="What is the VPN reset policy?",
        candidates=[],
        model=Mock(),
    )


def test_success_does_not_retry(mock_dependencies):

    mock_rerank, mock_sleep = mock_dependencies

    mock_rerank.return_value = make_result(
        "supported"
    )

    result = execute()

    assert result.status == "supported"

    assert mock_rerank.call_count == 1

    mock_sleep.assert_not_called()


def test_recovers_from_temporary_503(
    mock_dependencies,
):

    mock_rerank, mock_sleep = mock_dependencies

    mock_rerank.side_effect = [
        make_result("model_error", 503),
        make_result("supported"),
    ]

    result = execute()

    assert result.status == "supported"

    assert mock_rerank.call_count == 2

    mock_sleep.assert_called_once()


def test_retry_limit_is_enforced(
    mock_dependencies,
):

    mock_rerank, mock_sleep = mock_dependencies

    mock_rerank.return_value = make_result(
        "model_error",
        503,
    )

    result = execute()

    assert result.status == "model_error"

    assert result.error_code == 503

    assert result.answerable is False

    assert result.selected == []

    assert mock_rerank.call_count == 2

    mock_sleep.assert_called_once()


@pytest.mark.parametrize(
    "error_code",
    [
        400,
        401,
        403,
        429,
        None,
    ],
)
def test_non_retryable_errors(
    mock_dependencies,
    error_code,
):

    mock_rerank, mock_sleep = mock_dependencies

    mock_rerank.return_value = make_result(
        "model_error",
        error_code,
    )

    result = execute()

    assert result.status == "model_error"

    assert result.error_code == error_code

    assert mock_rerank.call_count == 1

    mock_sleep.assert_not_called()


@pytest.mark.parametrize(
    "status",
    [
        "insufficient_evidence",
        "validation_failed",
    ],
)
def test_evidence_failures_are_not_retried(
    mock_dependencies,
    status,
):

    mock_rerank, mock_sleep = mock_dependencies

    mock_rerank.return_value = make_result(status)

    result = execute()

    assert result.status == status

    assert result.answerable is False

    assert mock_rerank.call_count == 1

    mock_sleep.assert_not_called()
