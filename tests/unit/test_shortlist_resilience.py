from types import SimpleNamespace

import pytest

from src.helpdesk.rag import resilience


def candidates():

    return [
        SimpleNamespace(
            chunk_id=index,
            content=f"Passage {index}",
        )
        for index in range(10)
    ]


def make_result(status):

    return SimpleNamespace(
        status=status,
    )


def enable_local(monkeypatch):

    monkeypatch.setenv(
        "LOCAL_RERANK_ENABLED",
        "true",
    )

    monkeypatch.setattr(
        resilience,
        "shortlist_candidates",
        lambda **kwargs: kwargs["candidates"][:6],
    )


def test_local_shortlist_used(monkeypatch):

    enable_local(monkeypatch)

    received = []

    def fake_rerank(**kwargs):

        received.append(
            len(kwargs["candidates"])
        )

        return make_result("supported")

    monkeypatch.setattr(
        resilience,
        "_rerank_with_retry",
        fake_rerank,
    )

    result = resilience.rerank_with_retry(
        "Question",
        candidates(),
        object(),
    )

    assert result.status == "supported"

    assert received == [6]


def test_insufficient_shortlist_fallback(
    monkeypatch,
):

    enable_local(monkeypatch)

    received = []

    def fake_rerank(**kwargs):

        count = len(
            kwargs["candidates"]
        )

        received.append(count)

        if count == 6:
            return make_result(
                "insufficient_evidence"
            )

        return make_result("supported")

    monkeypatch.setattr(
        resilience,
        "_rerank_with_retry",
        fake_rerank,
    )

    result = resilience.rerank_with_retry(
        "Question",
        candidates(),
        object(),
    )

    assert result.status == "supported"

    assert received == [6, 10]


def test_local_model_failure_fallback(
    monkeypatch,
):

    enable_local(monkeypatch)

    def fail_local(**kwargs):

        raise RuntimeError(
            "Local model unavailable"
        )

    monkeypatch.setattr(
        resilience,
        "shortlist_candidates",
        fail_local,
    )

    received = []

    def fake_rerank(**kwargs):

        received.append(
            len(kwargs["candidates"])
        )

        return make_result("supported")

    monkeypatch.setattr(
        resilience,
        "_rerank_with_retry",
        fake_rerank,
    )

    resilience.rerank_with_retry(
        "Question",
        candidates(),
        object(),
    )

    assert received == [10]


@pytest.mark.parametrize(
    "status",
    [
        "validation_failed",
        "model_error",
    ],
)
def test_no_extra_fallback_for_failure(
    monkeypatch,
    status,
):

    enable_local(monkeypatch)

    received = []

    def fake_rerank(**kwargs):

        received.append(
            len(kwargs["candidates"])
        )

        return make_result(status)

    monkeypatch.setattr(
        resilience,
        "_rerank_with_retry",
        fake_rerank,
    )

    result = resilience.rerank_with_retry(
        "Question",
        candidates(),
        object(),
    )

    assert result.status == status

    assert received == [6]


def test_authorization_failure_blocks_local_model(
    monkeypatch,
):

    enable_local(monkeypatch)

    def deny_access():

        raise PermissionError(
            "Access revoked"
        )

    def unexpected_call(**kwargs):

        pytest.fail(
            "Model must not be called"
        )

    monkeypatch.setattr(
        resilience,
        "shortlist_candidates",
        unexpected_call,
    )

    monkeypatch.setattr(
        resilience,
        "_rerank_with_retry",
        unexpected_call,
    )

    with pytest.raises(PermissionError):

        resilience.rerank_with_retry(
            "Question",
            candidates(),
            object(),
            before_attempt=deny_access,
        )


def test_disabled_local_reranker(
    monkeypatch,
):

    monkeypatch.setenv(
        "LOCAL_RERANK_ENABLED",
        "false",
    )

    received = []

    def fake_rerank(**kwargs):

        received.append(
            len(kwargs["candidates"])
        )

        return make_result("supported")

    monkeypatch.setattr(
        resilience,
        "_rerank_with_retry",
        fake_rerank,
    )

    resilience.rerank_with_retry(
        "Question",
        candidates(),
        object(),
    )

    assert received == [10]