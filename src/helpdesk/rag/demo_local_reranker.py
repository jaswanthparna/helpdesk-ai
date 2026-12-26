from time import perf_counter

from src.helpdesk.rag.local_reranker import (
    create_local_reranker,
    rerank_texts,
)


DOCUMENTS = [

    (
        "Annual Leave Policy",
        "Employees may carry forward a maximum "
        "of 10 unused annual leave days into "
        "the next calendar year.",
    ),

    (
        "IT Access and VPN Policy",
        "Employees who forget their VPN password "
        "must open the approved IT self-service "
        "portal, select Reset Password and "
        "complete identity verification.",
    ),

    (
        "Remote Work Policy",
        "Employees working remotely must use "
        "company-approved devices, enable MFA "
        "and connect through the corporate VPN.",
    ),

    (
        "Expense Reimbursement Policy",
        "Expense reimbursement claims must "
        "be submitted within 30 calendar days "
        "of the expense date.",
    ),

    (
        "IT Asset Policy",
        "Standard laptop replacement eligibility "
        "begins after 36 months of use.",
    ),
]


QUESTIONS = [

    "How do I reset my forgotten VPN password?",

    "Can I transfer unused vacation days "
    "to next year?",

    "When can I replace my company laptop?",

    "How long do I have to submit my "
    "expense reimbursement claim?",

]


def main() -> None:

    print("\nInitializing local reranker...")

    started_at = perf_counter()

    encoder = create_local_reranker()

    loading_seconds = (
        perf_counter() - started_at
    )

    print("Local reranker initialized!")

    print(
        f"Model loading time: "
        f"{loading_seconds:.3f}s"
    )

    print("\n" + "=" * 60)

    texts = [
        content
        for _, content in DOCUMENTS
    ]

    for question in QUESTIONS:

        print(f"\nQuestion: {question}")

        start = perf_counter()

        ranked = rerank_texts(
            question,
            texts,
            encoder=encoder,
        )

        elapsed = perf_counter() - start

        print("\nReranked results:")

        for position, result in enumerate(
            ranked,
            start=1,
        ):

            title, _ = DOCUMENTS[
                result.index
            ]

            print(
                f"{position}. {title} "
                f"| score: {result.score:.6f}"
            )

        best = ranked[0]

        print(
            "\nMost relevant document: "
            f"{DOCUMENTS[best.index][0]}"
        )

        print(
            f"Reranking latency: "
            f"{elapsed:.3f}s"
        )

        print("-" * 60)

    print("\nLocal reranking demo completed!")


if __name__ == "__main__":

    main()