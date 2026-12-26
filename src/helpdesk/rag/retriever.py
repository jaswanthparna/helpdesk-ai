import logging
import re

from dataclasses import dataclass
from typing import Literal

from sqlalchemy import text

from src.helpdesk.database.connection import SessionLocal

from src.helpdesk.security.authorization import (
    authorize_policy_read,
)

from src.helpdesk.security.tokens import (
    verify_access_token,
)

from src.helpdesk.rag.embeddings import (
    GeminiPolicyEmbeddings,
)

from src.helpdesk.rag.ingestion import (
    EMBEDDING_PROFILE,
    validate_vector,
)


SearchMode = Literal[
    "dense",
    "sparse",
    "hybrid",
]

logger = logging.getLogger(__name__)

RRF_K = 60

MAX_QUERY_LENGTH = 2000

STOP_WORDS = {
    "a", "an", "the", "is", "am", "are",
    "was", "were", "i", "me", "my",
    "we", "our", "you", "your",
    "can", "could", "would", "should",
    "do", "does", "did",
    "what", "when", "where", "who", "how",
    "many", "much", "please", "tell",
    "to", "of", "for", "in", "on", "at",
    "and", "or", "it", "be", "have",
    "has", "had", "with", "about",
    "from", "while", "during", "which",
}


@dataclass(frozen=True)
class RetrievedChunk:

    chunk_id: int

    policy_code: str

    policy_title: str

    category: str

    version_number: int

    section_title: str

    source_path: str

    content: str

    dense_rank: int | None

    sparse_rank: int | None

    dense_score: float | None

    sparse_score: float | None

    rrf_score: float

    @property
    def citation_id(self) -> str:

        return (
            f"{self.policy_code}"
            f":v{self.version_number}"
            f":c{self.chunk_id}"
        )


def build_keyword_query(
    question: str,
) -> str:

    words = re.findall(
        r"[a-zA-Z0-9]+",
        question.lower(),
    )

    keywords = [
        word
        for word in words
        if word not in STOP_WORDS
        and (
            len(word) > 1
            or word.isdigit()
        )
    ]

    unique_keywords = list(
        dict.fromkeys(keywords)
    )

    return " OR ".join(
        unique_keywords[:30]
    )


def reciprocal_rank_fusion(
    dense_rank: int | None,
    sparse_rank: int | None,
    k: int = RRF_K,
) -> float:

    if k <= 0:
        raise ValueError(
            "RRF constant must be positive."
        )

    score = 0.0

    for rank in (
        dense_rank,
        sparse_rank,
    ):

        if rank is not None:

            if rank <= 0:
                raise ValueError(
                    "Ranks must be positive."
                )

            score += 1.0 / (k + rank)

    return score


HYBRID_SEARCH_SQL = text(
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

    ),

    eligible_chunks AS NOT MATERIALIZED (

        SELECT
            c.id AS chunk_id,
            d.policy_code,
            d.category,
            v.title AS policy_title,
            v.version_number,
            v.source_path,
            c.section_title,
            c.content,
            c.embedding,
            c.search_vector

        FROM policy_chunks c

        JOIN policy_versions v
            ON v.id = c.version_id

        JOIN policy_documents d
            ON d.id = v.document_id

        WHERE v.status = 'published'

        AND v.effective_date <= CURRENT_DATE

        AND v.embedding_model = :embedding_model

        AND v.embedding_dimension = :dimension

        AND v.embedding_profile = :embedding_profile

        AND 'policy:read' IN (
            SELECT permission_code
            FROM allowed_permissions
        )

        AND v.required_permission IN (
            SELECT permission_code
            FROM allowed_permissions
        )

        AND (
            CAST(:category AS text) IS NULL

            OR d.category = CAST(:category AS text)
        )

    ),

    dense_candidates AS (

        SELECT
            chunk_id,

            1 - (
                embedding <=>
                CAST(:query_vector AS vector(768))
            ) AS dense_score

        FROM eligible_chunks

        WHERE CAST(:run_dense AS boolean)

        ORDER BY
            embedding <=>
            CAST(:query_vector AS vector(768)),

            chunk_id

        LIMIT :candidate_k

    ),

    dense_results AS (

        SELECT
            chunk_id,
            dense_score,

            ROW_NUMBER() OVER (
                ORDER BY
                    dense_score DESC,
                    chunk_id
            ) AS dense_rank

        FROM dense_candidates

    ),

    keyword_query AS (

        SELECT websearch_to_tsquery(
            'english',
            :keyword_query
        ) AS query

    ),

    sparse_candidates AS (

        SELECT
            c.chunk_id,

            ts_rank(
                c.search_vector,
                q.query
            ) AS sparse_score

        FROM eligible_chunks c

        CROSS JOIN keyword_query q

        WHERE CAST(:run_sparse AS boolean)

        AND c.search_vector @@ q.query

        ORDER BY
            sparse_score DESC,
            c.chunk_id

        LIMIT :candidate_k

    ),

    sparse_results AS (

        SELECT
            chunk_id,
            sparse_score,

            ROW_NUMBER() OVER (
                ORDER BY
                    sparse_score DESC,
                    chunk_id
            ) AS sparse_rank

        FROM sparse_candidates

    ),

    combined_results AS (

        SELECT

            COALESCE(
                dense.chunk_id,
                sparse.chunk_id
            ) AS chunk_id,

            dense.dense_rank,
            dense.dense_score,

            sparse.sparse_rank,
            sparse.sparse_score

        FROM dense_results dense

        FULL OUTER JOIN sparse_results sparse

            ON dense.chunk_id = sparse.chunk_id

    )

    SELECT
        c.chunk_id,
        c.policy_code,
        c.category,
        c.policy_title,
        c.version_number,
        c.source_path,
        c.section_title,
        c.content,

        r.dense_rank,
        r.dense_score,

        r.sparse_rank,
        r.sparse_score

    FROM combined_results r

    JOIN eligible_chunks c

        ON c.chunk_id = r.chunk_id
    """
)


def retrieve_policies(
    access_token: str,
    question: str,
    embeddings: GeminiPolicyEmbeddings,
    mode: SearchMode = "hybrid",
    top_k: int = 5,
    candidate_k: int = 12,
    category: str | None = None,
) -> list[RetrievedChunk]:

    question = question.strip()

    if not question:
        raise ValueError(
            "Question cannot be empty."
        )

    if len(question) > MAX_QUERY_LENGTH:
        raise ValueError(
            "Question exceeds maximum length."
        )

    if mode not in {
        "dense", "sparse", "hybrid"
    }:
        raise ValueError(
            "Unsupported retrieval mode."
        )

    if not 1 <= top_k <= candidate_k <= 50:
        raise ValueError(
            "Invalid retrieval limits."
        )

    if category not in {
        None, "hr", "it"
    }:
        raise ValueError(
            "Invalid policy category."
        )

    if embeddings.dimension != 768:
        raise ValueError(
            "Expected 768-dimensional embeddings."
        )

    # Authorize policy access and record
    # the decision using existing audit logic.

    authorize_policy_read(
        access_token
    )

    run_dense = mode in {
        "dense", "hybrid"
    }

    run_sparse = mode in {
        "sparse", "hybrid"
    }

    # Sparse-only mode does not call
    # the Gemini embedding API.

    vector_parameter = None

    if run_dense:

        try:

            query_vector = embeddings.embed_query(
                question
            )

            validate_vector(
                query_vector,
                embeddings.dimension,
            )

            vector_parameter = str(
                query_vector
            )

        except Exception as exc:

            if mode != "hybrid":
                raise

            # Keyword search still works when the
            # embedding API is unavailable.

            logger.warning(
                "Query embedding failed, using keyword "
                "search only: error_type=%s",
                type(exc).__name__,
            )

            run_dense = False

    keyword_query = build_keyword_query(
        question
    )

    # Revalidate the token after embedding.
    # The SQL query also checks database session
    # status and current role permissions.

    claims = verify_access_token(
        access_token
    )

    parameters = {

        "employee_id": claims["sub"],

        "session_id": claims["jti"],

        "token_exp": claims["exp"],

        "embedding_model": (
            embeddings.model_name
        ),

        "dimension": embeddings.dimension,

        "embedding_profile": (
            EMBEDDING_PROFILE
        ),

        "category": category,

        "query_vector": vector_parameter,

        "keyword_query": keyword_query,

        "candidate_k": candidate_k,

        "run_dense": run_dense,

        "run_sparse": run_sparse,
    }

    with SessionLocal() as session:

        rows = session.execute(
            HYBRID_SEARCH_SQL,
            parameters,
        ).mappings().all()

    results: list[RetrievedChunk] = []

    for row in rows:

        result = RetrievedChunk(

            chunk_id=row["chunk_id"],

            policy_code=row["policy_code"],

            category=row["category"],

            policy_title=row["policy_title"],

            version_number=row[
                "version_number"
            ],

            section_title=row[
                "section_title"
            ],

            source_path=row[
                "source_path"
            ],

            content=row["content"],

            dense_rank=row[
                "dense_rank"
            ],

            sparse_rank=row[
                "sparse_rank"
            ],

            dense_score=row[
                "dense_score"
            ],

            sparse_score=row[
                "sparse_score"
            ],

            rrf_score=reciprocal_rank_fusion(
                row["dense_rank"],
                row["sparse_rank"],
            ),
        )

        results.append(result)

    results.sort(
        key=lambda item: (
            -item.rrf_score,
            item.chunk_id,
        )
    )

    return results[:top_k]