import os

from getpass import getpass
from dataclasses import asdict
from time import perf_counter
import json

from src.helpdesk.agent.model import (
    create_chat_model,
)

from src.helpdesk.rag.rerank_model import (
    create_rerank_model,
)

from src.helpdesk.rag.embeddings import (
    GeminiPolicyEmbeddings,
)

from src.helpdesk.rag.pipeline import (
    ask_policy_question,
)

from src.helpdesk.security.sessions import (
    login_employee,
    logout_employee,
)


def main() -> None:

    os.environ["LANGSMITH_TRACING"] = "false"
    os.environ["LANGCHAIN_TRACING_V2"] = "false"

    api_key = getpass(
        "Google Gemini API key: "
    ).strip()

    if not api_key:
        print("Google Gemini API key is required.")
        return

    os.environ["GOOGLE_API_KEY"] = api_key

    employee_id = input(
        "Employee ID: "
    ).strip().upper()

    password = getpass("Password: ")

    try:

        access_token = login_employee(
            employee_id,
            password,
        )

    except Exception as exc:

        print(
            f"Login failed: {type(exc).__name__}"
        )

        return

    finally:

        del password

    try:

        print("\nInitializing RAG pipeline...")

        embeddings = GeminiPolicyEmbeddings(
            api_key=api_key
        )

        rerank_model = create_rerank_model()

        generation_model = create_chat_model()

        verification_model = create_chat_model()

        print("\nHelpDesk AI — Advanced RAG")
        print("=" * 60)
        print("Hybrid retrieval: Enabled")
        print("Reciprocal Rank Fusion: Enabled")
        print("Evidence reranking: Enabled")
        print("Citation validation: Enabled")
        print("Faithfulness verification: Enabled")
        print("Authorization checks: Enabled")
        print("=" * 60)
        print("Type exit to quit.")

        while True:

            question = input(
                "\nQuestion: "
            ).strip()

            if question.lower() == "exit":
                break

            if not question:
                continue

            try:

                started_at = perf_counter()

                result = ask_policy_question(
                    access_token=access_token,
                    question=question,
                    embeddings=embeddings,
                    rerank_model=rerank_model,
                    generation_model=generation_model,
                    verification_model=verification_model,
                )

                elapsed = (
                    perf_counter() - started_at
                )

                print("\n" + "=" * 60)

                print(f"Status: {result.status}")

                print(
                    f"Answerable: {result.answerable}"
                )

                print("\nHelpDesk AI:")

                print(result.answer)

                print("\nSources:")
                print("-" * 40)

                if result.citations:

                    for index, citation in enumerate(
                        result.citations,
                        start=1,
                    ):

                        print(
                            f"\nSource {index}"
                        )

                        print(
                            f"Policy: "
                            f"{citation.policy_title}"
                        )

                        print(
                            f"Section: "
                            f"{citation.section_title}"
                        )

                        print(
                            f"Version: "
                            f"{citation.version_number}"
                        )

                        print(
                            f"Citation: "
                            f"{citation.citation_id}"
                        )

                        print(
                            f"Document: "
                            f"{citation.source_path}"
                        )

                else:

                    print("No supporting citations.")

                print("\nPerformance metrics")
                print("-" * 40)

                print(
                    json.dumps(
                        asdict(result.metrics),
                        indent=4,
                        default=str,
                    )
                )

                print(
                    f"\nTotal request latency: "
                    f"{elapsed:.3f}s"
                )

                print("=" * 60)

            except Exception as exc:

                print(
                    f"Request failed: "
                    f"{type(exc).__name__}"
                )

    except KeyboardInterrupt:

        print("\nDemo interrupted.")

    except Exception as exc:

        print(
            f"Initialization failed: "
            f"{type(exc).__name__}"
        )

    finally:

        logout_employee(access_token)

        print("\nSession logged out.")


if __name__ == "__main__":
    main()