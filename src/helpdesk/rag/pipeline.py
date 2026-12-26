import logging
import os

from dataclasses import dataclass
from time import perf_counter

from src.helpdesk.rag.embeddings import (
    GeminiPolicyEmbeddings,
)

from src.helpdesk.rag.retriever import (
    retrieve_policies,
)

from src.helpdesk.rag.resilience import (
    rerank_with_retry,
)

from src.helpdesk.rag.answer_generator import (
    generate_grounded_answer,
)

from src.helpdesk.rag.extractive_fallback import (
    extract_policy_evidence,
)

from src.helpdesk.rag.policy_access import (
    PolicyEvidenceAccessError,
    revalidate_policy_chunks,
)

from src.helpdesk.security.authorization import (
    AuthorizationError,
)

from src.helpdesk.security.tokens import (
    TokenError,
)


logger = logging.getLogger(__name__)


class RAGDeadlineExceeded(RuntimeError):

    """The available model-call budget has expired."""


@dataclass(frozen=True)
class PolicyCitation:

    citation_id: str

    policy_code: str

    policy_title: str

    version_number: int

    section_title: str

    source_path: str


@dataclass(frozen=True)
class RAGMetrics:

    retrieval_seconds: float = 0.0

    reranking_seconds: float = 0.0

    generation_seconds: float = 0.0

    total_seconds: float = 0.0

    retrieved_count: int = 0

    selected_count: int = 0


@dataclass(frozen=True)
class RAGResponse:

    status: str

    answer: str

    citations: tuple[PolicyCitation, ...]

    metrics: RAGMetrics

    @property
    def answerable(self) -> bool:

        return self.status == "supported"


def get_request_budget() -> float:

    try:

        configured = float(

            os.getenv(
                "RAG_REQUEST_BUDGET_SECONDS",
                "25",
            )
        )

        if not 5 <= configured <= 120:

            return 25.0

        return configured

    except ValueError:

        return 25.0


def build_citation(
    chunk,
) -> PolicyCitation:

    return PolicyCitation(

        citation_id=chunk.citation_id,

        policy_code=chunk.policy_code,

        policy_title=chunk.policy_title,

        version_number=chunk.version_number,

        section_title=chunk.section_title,

        source_path=chunk.source_path,
    )


def ask_policy_question(
    access_token: str,
    question: str,
    embeddings: GeminiPolicyEmbeddings,
    rerank_model,
    generation_model,
    verification_model,
) -> RAGResponse:

    started_at = perf_counter()

    deadline = (

        started_at

        + get_request_budget()
    )

    retrieval_seconds = 0.0

    reranking_seconds = 0.0

    generation_seconds = 0.0

    retrieved_count = 0

    selected_count = 0

    candidates = []


    def finish(
        status: str,
        answer: str,
        citations: tuple[PolicyCitation, ...] = (),
    ) -> RAGResponse:

        metrics = RAGMetrics(

            retrieval_seconds=retrieval_seconds,

            reranking_seconds=reranking_seconds,

            generation_seconds=generation_seconds,

            total_seconds=(

                perf_counter() - started_at
            ),

            retrieved_count=retrieved_count,

            selected_count=selected_count,
        )

        return RAGResponse(

            status=status,

            answer=answer,

            citations=citations,

            metrics=metrics,
        )


    def check_access() -> None:

        revalidate_policy_chunks(

            access_token=access_token,

            chunks=candidates,
        )


    def before_model_call() -> None:

        # Always recheck authorization.

        check_access()

        # Do not initiate another model call
        # if the request budget is exhausted.

        if perf_counter() >= deadline:

            raise RAGDeadlineExceeded(
                "RAG model-call budget exhausted."
            )


    def model_failure_response() -> RAGResponse:

        nonlocal selected_count

        # Fallback must never bypass authorization.

        check_access()

        evidence = extract_policy_evidence(

            question=question,

            candidates=candidates,
        )

        if evidence is not None:

            # Ensure that the selected passage is
            # still active and authorized.

            revalidate_policy_chunks(

                access_token=access_token,

                chunks=[evidence.chunk],
            )

            check_access()

            selected_count = 1

            logger.info(

                "RAG extractive fallback used."
            )

            return finish(

                status="supported",

                answer=evidence.answer,

                citations=(
                    build_citation(evidence.chunk),
                ),
            )

        return finish(

            status="model_error",

            answer=(

                "The AI service could not process "

                "your request. Please try again later."
            ),
        )


    try:

        question = question.strip()

        if not question:

            return finish(

                "invalid_question",

                "Please enter an HR or IT question.",
            )

        if len(question) > 2000:

            return finish(

                "invalid_question",

                "Your question exceeds the allowed length.",
            )

        # ------------------------------------------
        # Stage 1: Hybrid retrieval
        # ------------------------------------------

        stage_start = perf_counter()

        try:

            candidates = retrieve_policies(

                access_token=access_token,

                question=question,

                embeddings=embeddings,

                mode="hybrid",

                top_k=10,

                candidate_k=12,
            )

        finally:

            retrieval_seconds = (

                perf_counter() - stage_start
            )

        retrieved_count = len(candidates)

        if not candidates:

            check_access()

            return finish(

                "insufficient_evidence",

                "I could not find relevant company "

                "policy information.",
            )

        # ------------------------------------------
        # Stage 2: Authorized reranking
        # ------------------------------------------

        stage_start = perf_counter()

        try:

            rerank_result = rerank_with_retry(

                question=question,

                candidates=candidates,

                model=rerank_model,

                before_attempt=before_model_call,
            )

        except RAGDeadlineExceeded:

            rerank_result = None

        finally:

            reranking_seconds = (

                perf_counter() - stage_start
            )

        if rerank_result is None:

            return model_failure_response()

        selected_count = len(

            rerank_result.selected
        )

        # Verify that all selected evidence
        # belongs to this retrieval request.

        candidate_map = {

            chunk.citation_id: chunk

            for chunk in candidates
        }

        for item in rerank_result.selected:

            if candidate_map.get(

                item.chunk.citation_id

            ) != item.chunk:

                raise PolicyEvidenceAccessError(

                    "Selected evidence does not match "

                    "the retrieved candidates."
                )

        if rerank_result.status == "model_error":

            return model_failure_response()

        # ------------------------------------------
        # Stage 3: Grounded generation
        # and independent verification
        # ------------------------------------------

        stage_start = perf_counter()

        try:

            grounded_answer = generate_grounded_answer(

                question=question,

                rerank_result=rerank_result,

                generation_model=generation_model,

                verification_model=verification_model,

                before_model_call=before_model_call,
            )

        except RAGDeadlineExceeded:

            grounded_answer = None

        finally:

            generation_seconds = (

                perf_counter() - stage_start
            )

        if grounded_answer is None:

            return model_failure_response()

        if grounded_answer.status == "model_error":

            return model_failure_response()

        # Do not use fallback for:
        # - insufficient_evidence
        # - validation_failed
        #
        # These must retain their original
        # safe refusal behavior.

        # ------------------------------------------
        # Stage 4: Trusted citation metadata
        # ------------------------------------------

        citations = []

        if grounded_answer.answerable:

            selected_map = {

                item.chunk.citation_id: item.chunk

                for item in rerank_result.selected
            }

            seen = set()

            for claim in grounded_answer.claims:

                for citation_id in claim.citation_ids:

                    if citation_id in seen:

                        continue

                    chunk = selected_map.get(
                        citation_id
                    )

                    if chunk is None:

                        raise PolicyEvidenceAccessError(

                            "Unknown final answer citation."
                        )

                    citations.append(

                        build_citation(chunk)
                    )

                    seen.add(citation_id)

        # ------------------------------------------
        # Stage 5: Final authorization
        # ------------------------------------------

        check_access()

        return finish(

            status=grounded_answer.status,

            answer=grounded_answer.answer,

            citations=tuple(citations),
        )

    except (

        TokenError,

        AuthorizationError,

        PolicyEvidenceAccessError,

    ) as exc:

        logger.warning(

            "RAG access denied: error_type=%s",

            type(exc).__name__,
        )

        return finish(

            "access_denied",

            "You are not authorized to access this "

            "information, or the policy has changed. "

            "Please sign in again or retry your request.",
        )

    except Exception as exc:

        logger.warning(

            "RAG pipeline failed: error_type=%s",

            type(exc).__name__,
        )

        return finish(

            "service_error",

            "The policy assistance service is "

            "temporarily unavailable. "

            "Please try again later.",
        ) 