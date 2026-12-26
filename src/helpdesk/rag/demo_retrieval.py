from getpass import getpass
from time import perf_counter

from src.helpdesk.security.sessions import (
    login_employee,
    logout_employee,
)

from src.helpdesk.rag.embeddings import (
    GeminiPolicyEmbeddings,
)

from src.helpdesk.rag.retriever import (
    retrieve_policies,
    build_keyword_query,
)


def display_score(
    score: float | None,
) -> str:

    if score is None:
        return "N/A"

    return f"{score:.5f}"


def main() -> None:

    api_key = getpass(
        "Google Gemini API key: "
    )

    employee_id = input(
        "Employee ID: "
    ).strip()

    password = getpass(
        "Password: "
    )

    access_token = login_employee(
        employee_id,
        password,
    )

    del password

    try:

        embeddings = GeminiPolicyEmbeddings(
            api_key=api_key
        )

        print(
            "\nSecure policy retrieval is ready."
        )

        print(
            "Type exit to quit."
        )

        print(
            "Use /dense, /sparse or /hybrid "
            "to change search mode."
        )

        mode = "hybrid"

        while True:

            question = input(
                f"\nSearch [{mode}]: "
            ).strip()

            if question.lower() == "exit":
                break

            if question in {
                "/dense",
                "/sparse",
                "/hybrid",
            }:

                mode = question[1:]

                print(
                    f"Search mode: {mode}"
                )

                continue

            if not question:
                continue

            try:

                started_at = perf_counter()

                results = retrieve_policies(
                    access_token=access_token,
                    question=question,
                    embeddings=embeddings,
                    mode=mode,
                    top_k=5,
                    candidate_k=12,
                )

                elapsed = (
                    perf_counter() - started_at
                )

                print(
                    "\nKeywords:",
                    build_keyword_query(
                        question
                    ),
                )

                print(
                    f"Results: {len(results)}"
                )

                print(
                    f"Latency: {elapsed:.3f}s"
                )

                if not results:

                    print(
                        "No authorized policy "
                        "passages found."
                    )

                    continue

                for index, result in enumerate(
                    results,
                    start=1,
                ):

                    print("\n" + "-" * 60)

                    print(
                        f"Rank {index}: "
                        f"{result.section_title}"
                    )

                    print(
                        f"Policy: {result.policy_code}"
                    )

                    print(
                        f"Citation: {result.citation_id}"
                    )

                    print(
                        f"Version: "
                        f"{result.version_number}"
                    )

                    print(
                        f"Dense rank: "
                        f"{result.dense_rank}"
                    )

                    print(
                        f"Dense score: "
                        f"{display_score(result.dense_score)}"
                    )

                    print(
                        f"Sparse rank: "
                        f"{result.sparse_rank}"
                    )

                    print(
                        f"Sparse score: "
                        f"{display_score(result.sparse_score)}"
                    )

                    print(
                        f"RRF score: "
                        f"{result.rrf_score:.5f}"
                    )

                    print(
                        f"\nContent:\n{result.content}"
                    )

            except Exception as exc:

                print(
                    "Retrieval failed: "
                    f"{type(exc).__name__}"
                )

                # Do not log complete API responses
                # or credentials.

    finally:

        logout_employee(
            access_token
        )

        print(
            "\nSession logged out."
        )


if __name__ == "__main__":
    main()