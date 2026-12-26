from src.helpdesk.rag.retriever import (
    RetrievedChunk,
)

from src.helpdesk.rag.local_reranker import (
    rerank_texts,
)


def shortlist_candidates(
    question: str,
    candidates: list[RetrievedChunk],
    *,
    top_k: int = 6,
    preserve_rrf: int = 2,
    encoder=None,
) -> list[RetrievedChunk]:

    if top_k < 1:
        raise ValueError(
            "top_k must be positive."
        )

    if not 0 <= preserve_rrf <= top_k:
        raise ValueError(
            "Invalid preserve_rrf value."
        )

    if len(candidates) <= top_k:
        return list(candidates)

    documents = [
        candidate.content
        for candidate in candidates
    ]

    rankings = rerank_texts(
        question=question,
        documents=documents,
        encoder=encoder,
    )

    # Preserve the strongest original
    # hybrid retrieval candidates.

    selected_indices = set(
        range(preserve_rrf)
    )

    # Fill remaining slots using
    # cross-encoder relevance scores.

    for ranking in rankings:

        if len(selected_indices) >= top_k:
            break

        selected_indices.add(
            ranking.index
        )

    # Return the selected candidates
    # in cross-encoder relevance order.

    return [
        candidates[ranking.index]
        for ranking in rankings
        if ranking.index in selected_indices
    ]