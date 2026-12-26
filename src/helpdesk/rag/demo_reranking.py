
import os

from getpass import getpass
from time import perf_counter

from src.helpdesk.rag.rerank_model import (
    create_rerank_model,
)

from src.helpdesk.security.sessions import (
    login_employee,
    logout_employee,
)

from src.helpdesk.security.authorization import (
    authorize_policy_read,
)

from src.helpdesk.rag.embeddings import (
    GeminiPolicyEmbeddings,
)

from src.helpdesk.rag.retriever import (
    retrieve_policies,
)

from src.helpdesk.rag.resilience import (
    rerank_with_retry,
)


def main() -> None:

    # Disable external tracing for this demo.

    os.environ["LANGSMITH_TRACING"] = "false"

    os.environ["LANGCHAIN_TRACING_V2"] = "false"

    # Read API credentials securely.

    api_key = getpass(
        "Google Gemini API key: "
    ).strip()

    if not api_key:

        print("Google Gemini API key is required.")

        return

    os.environ["GOOGLE_API_KEY"] = api_key

    # Authenticate the employee.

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

        # Initialize embedding and reranking models.

        embeddings = GeminiPolicyEmbeddings(
            api_key=api_key
        )

        model = create_rerank_model()

        print(
            "\nAdvanced retrieval and reranking ready."
        )

        print(
            "Automatic retry protection enabled."
        )

        print(
            "Type exit to quit."
        )

        while True:

            question = input(
                "\nQuestion: "
            ).strip()

            if question.lower() == "exit":
                break

            if not question:
                continue

            try:

                start = perf_counter()

                # --------------------------------------
                # Stage 1: Secure hybrid retrieval
                # --------------------------------------

                candidates = retrieve_policies(
                    access_token=access_token,
                    question=question,
                    embeddings=embeddings,
                    mode="hybrid",
                    top_k=10,
                    candidate_k=12,
                )

                retrieval_latency = (
                    perf_counter() - start
                )

                print(
                    "\nInitial RRF ranking:"
                )

                if not candidates:

                    print(
                        "No eligible policy passages found."
                    )

                for index, candidate in enumerate(
                    candidates,
                    start=1,
                ):

                    print(
                        f"{index}. "
                        f"{candidate.section_title}"
                    )

                # --------------------------------------
                # Stage 2: Intelligent reranking
                # with bounded automatic retry
                # --------------------------------------

                rerank_start = perf_counter()

                result = rerank_with_retry(
                    question=question,
                    candidates=candidates,
                    model=model,
                )

                rerank_latency = (
                    perf_counter()
                    - rerank_start
                )

                # --------------------------------------
                # Stage 3: Recheck policy authorization
                # --------------------------------------

                authorize_policy_read(
                    access_token
                )

                # --------------------------------------
                # Stage 4: Display reranked candidates
                # --------------------------------------

                print(
                    "\nReranked candidates:"
                )

                if not result.ranked:

                    print(
                        "No validated ranking available."
                    )

                for index, item in enumerate(
                    result.ranked,
                    start=1,
                ):

                    print(
                        f"{index}. "
                        f"{item.chunk.section_title}"
                        f" | relevance: "
                        f"{item.relevance}/3"
                    )

                print(
                    f"\nStatus: {result.status}"
                )

                print(
                    f"Answerable: {result.answerable}"
                )

                # --------------------------------------
                # Stage 5: Handle result status
                # --------------------------------------

                if result.status == "model_error":

                    if result.error_code in {
                        408,
                        429,
                        500,
                        502,
                        503,
                        504,
                    }:

                        print(
                            "\nThe AI service is temporarily "
                            "unavailable or rate-limited. "
                            "Please try again later."
                        )

                    else:

                        print(
                            "\nThe AI service could not "
                            "process the reranking request."
                        )

                    if result.error_code is not None:

                        print(
                            f"Provider error code: "
                            f"{result.error_code}"
                        )

                elif result.status == "validation_failed":

                    print(
                        "\nThe retrieved evidence "
                        "could not be validated."
                    )

                    print(
                        "No unsupported evidence "
                        "will be returned."
                    )

                elif (
                    result.status == "supported"
                    and result.answerable
                ):

                    print(
                        "\nSelected supporting evidence:"
                    )

                    for item in result.selected:

                        print(
                            f"\nCitation: "
                            f"{item.chunk.citation_id}"
                        )

                        print(
                            f"Evidence: "
                            f"{item.evidence_quote}"
                        )

                else:

                    print(
                        "\nCannot provide a supported "
                        "answer from the available "
                        "policy evidence."
                    )

                # --------------------------------------
                # Stage 6: Performance monitoring
                # --------------------------------------

                total_latency = (
                    perf_counter() - start
                )

                print(
                    "\nPerformance metrics"
                )

                print(
                    "-" * 40
                )

                print(
                    f"Retrieved candidates: "
                    f"{len(candidates)}"
                )

                print(
                    f"Reranked candidates: "
                    f"{len(result.ranked)}"
                )

                print(
                    f"Selected evidence: "
                    f"{len(result.selected)}"
                )

                print(
                    f"Retrieval latency: "
                    f"{retrieval_latency:.3f}s"
                )

                print(
                    f"Reranking latency: "
                    f"{rerank_latency:.3f}s"
                )

                print(
                    f"Total latency: "
                    f"{total_latency:.3f}s"
                )

                print(
                    "-" * 40
                )

            except Exception as exc:

                # Avoid exposing sensitive exception
                # details, credentials or employee data.

                print(
                    "\nOperation failed: "
                    f"{type(exc).__name__}"
                )

    except (KeyboardInterrupt, EOFError):

        print(
            "\nClosing HelpDesk AI."
        )

    finally:

        logout_employee(
            access_token
        )

        print(
            "\nSession logged out."
        )


if __name__ == "__main__":
    main()
