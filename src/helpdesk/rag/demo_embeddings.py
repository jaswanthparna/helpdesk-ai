import math
from getpass import getpass
from time import perf_counter

from src.helpdesk.rag.embeddings import (
    GeminiPolicyEmbeddings,
)


def cosine_similarity(
    first: list[float],
    second: list[float],
) -> float:
    if len(first) != len(second):
        raise ValueError(
            "Vector dimensions must match."
        )

    dot_product = sum(
        a * b
        for a, b in zip(first, second)
    )

    first_norm = math.sqrt(
        sum(a * a for a in first)
    )

    second_norm = math.sqrt(
        sum(b * b for b in second)
    )

    if first_norm == 0 or second_norm == 0:
        raise ValueError(
            "Cannot compare zero vectors."
        )

    return dot_product / (
        first_norm * second_norm
    )


def main() -> None:
    api_key = getpass(
        "Google Gemini API key: "
    )

    embeddings = GeminiPolicyEmbeddings(
        api_key=api_key
    )

    documents = [
        (
            "Annual Leave Policy",
            "Employees receive 24 days of annual leave "
            "and may carry forward a maximum of "
            "10 unused days into the next year.",
        ),
        (
            "VPN Password Policy",
            "Employees must reset their VPN password "
            "through the IT self-service portal.",
        ),
        (
            "Expense Reimbursement Policy",
            "Employees must submit expense receipts "
            "within 30 days of making a purchase.",
        ),
    ]

    question = (
        "Can I transfer unused vacation days "
        "to next year?"
    )

    print("\nGenerating document embeddings...")

    start = perf_counter()

    document_vectors = [
        embeddings.embed_document(
            text=content,
            title=title,
        )
        for title, content in documents
    ]

    print("Document embeddings generated.")

    print("\nGenerating query embedding...")

    query_vector = embeddings.embed_query(
        question
    )

    elapsed = perf_counter() - start

    print(f"\nModel: {embeddings.model_name}")

    print(
        f"Embedding dimension: {len(query_vector)}"
    )

    print(
        f"Documents embedded: "
        f"{len(document_vectors)}"
    )

    print(f"Total latency: {elapsed:.2f}s")

    print(f"\nQuestion: {question}")

    results = []

    for document, vector in zip(
        documents,
        document_vectors,
    ):
        title, _ = document

        score = cosine_similarity(
            query_vector,
            vector,
        )

        results.append((title, score))

    results.sort(
        key=lambda item: item[1],
        reverse=True,
    )

    print("\nRetrieval ranking:")

    for rank, (title, score) in enumerate(
        results,
        start=1,
    ):
        print(
            f"{rank}. {title}: {score:.4f}"
        )

    print("\nMost relevant document:")

    print(results[0][0])

    if results[0][0] == "Annual Leave Policy":
        print(
            "\nEmbedding smoke test passed!"
        )
    else:
        raise RuntimeError(
            "Unexpected retrieval ranking. "
            "Inspect the embedding results."
        )


if __name__ == "__main__":
    main()