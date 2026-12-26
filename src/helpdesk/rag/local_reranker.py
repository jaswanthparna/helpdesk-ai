import math
import os

from dataclasses import dataclass
from functools import lru_cache

from dotenv import load_dotenv


@dataclass(frozen=True)
class LocalRanking:

    index: int

    score: float


@lru_cache(maxsize=1)
def create_local_reranker():

    from fastembed.rerank.cross_encoder import (
        TextCrossEncoder,
    )

    load_dotenv()

    model_name = os.getenv(
        "LOCAL_RERANK_MODEL",
        "Xenova/ms-marco-MiniLM-L-6-v2",
    ).strip()

    threads = int(
        os.getenv("LOCAL_RERANK_THREADS", "2")
    )

    if threads < 1:

        raise ValueError(
            "LOCAL_RERANK_THREADS must be "
            "at least one."
        )

    return TextCrossEncoder(
        model_name=model_name,
        threads=threads,
    )


def rerank_texts(
    question: str,
    documents: list[str],
    *,
    encoder=None,
) -> list[LocalRanking]:

    if not question.strip():

        raise ValueError(
            "Question cannot be empty."
        )

    if not documents:

        return []

    if any(
        not document.strip()
        for document in documents
    ):

        raise ValueError(
            "Documents cannot be empty."
        )

    if encoder is None:

        encoder = create_local_reranker()

    raw_scores = list(
        encoder.rerank(
            question,
            documents,
        )
    )

    if len(raw_scores) != len(documents):

        raise RuntimeError(
            "Reranker returned an invalid "
            "number of scores."
        )

    rankings: list[LocalRanking] = []

    for index, raw_score in enumerate(
        raw_scores
    ):

        score = float(raw_score)

        if not math.isfinite(score):

            raise RuntimeError(
                "Reranker returned an invalid score."
            )

        rankings.append(
            LocalRanking(
                index=index,
                score=score,
            )
        )

    return sorted(
        rankings,
        key=lambda item: (
            -item.score,
            item.index,
        ),
    )
