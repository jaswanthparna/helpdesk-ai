import logging
import os
import random
import time

from collections.abc import Callable
from time import perf_counter

from src.helpdesk.rag.retriever import (
    RetrievedChunk,
)

from src.helpdesk.rag.reranker import (
    RerankResult,
    rerank_candidates,
)

from src.helpdesk.rag.shortlist import (
    shortlist_candidates,
)


logger = logging.getLogger(__name__)


RETRYABLE_STATUS_CODES = {
    408,
    500,
    502,
    503,
    504,
}

MAX_ATTEMPTS = 2

BASE_DELAY_SECONDS = 1.0

MAX_DELAY_SECONDS = 4.0


def _rerank_with_retry(
    question: str,
    candidates: list[RetrievedChunk],
    model,
    *,
    before_attempt: Callable[[], None] | None = None,
) -> RerankResult:

    for attempt in range(
        1,
        MAX_ATTEMPTS + 1,
    ):

        if before_attempt is not None:
            before_attempt()

        result = rerank_candidates(
            question=question,
            candidates=candidates,
            model=model,
        )

        if result.status != "model_error":
            return result

        if (
            result.error_code
            not in RETRYABLE_STATUS_CODES
        ):
            return result

        if attempt >= MAX_ATTEMPTS:

            logger.warning(
                "Reranking retries exhausted: "
                "error_code=%s attempts=%s",
                result.error_code,
                attempt,
            )

            return result

        delay = min(
            MAX_DELAY_SECONDS,
            BASE_DELAY_SECONDS
            * (2 ** (attempt - 1))
            + random.uniform(0.0, 1.0),
        )

        logger.warning(
            "Temporary reranking failure: "
            "error_code=%s retry_in=%.2fs",
            result.error_code,
            delay,
        )

        time.sleep(delay)

    raise RuntimeError(
        "Unexpected reranking retry state."
    )


def rerank_with_retry(
    question: str,
    candidates: list[RetrievedChunk],
    model,
    *,
    before_attempt: Callable[[], None] | None = None,
) -> RerankResult:

    local_enabled = (
        os.getenv(
            "LOCAL_RERANK_ENABLED",
            "false",
        ).strip().lower()
        == "true"
    )

    if not local_enabled or not candidates:

        return _rerank_with_retry(
            question=question,
            candidates=candidates,
            model=model,
            before_attempt=before_attempt,
        )

    # Authorization is checked before
    # processing policy evidence locally.

    if before_attempt is not None:
        before_attempt()

    started_at = perf_counter()

    try:

        shortlisted = shortlist_candidates(
            question=question,
            candidates=candidates,
            top_k=6,
            preserve_rrf=2,
        )

    except Exception as exc:

        # Local inference failure must not
        # cause the whole application to crash.

        logger.warning(
            "Local reranking unavailable: "
            "error_type=%s",
            type(exc).__name__,
        )

        return _rerank_with_retry(
            question=question,
            candidates=candidates,
            model=model,
            before_attempt=before_attempt,
        )

    logger.info(
        "Local reranking completed: "
        "original_count=%s "
        "shortlisted_count=%s "
        "latency_seconds=%.3f",
        len(candidates),
        len(shortlisted),
        perf_counter() - started_at,
    )

    result = _rerank_with_retry(
        question=question,
        candidates=shortlisted,
        model=model,
        before_attempt=before_attempt,
    )

    # If shortlisting removed necessary
    # evidence, reassess the original pool.

    if (
        result.status == "insufficient_evidence"
        and len(shortlisted) < len(candidates)
    ):

        logger.info(
            "Shortlist evidence insufficient; "
            "reassessing original candidates."
        )

        return _rerank_with_retry(
            question=question,
            candidates=candidates,
            model=model,
            before_attempt=before_attempt,
        )

    return result