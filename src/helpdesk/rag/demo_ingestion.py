from getpass import getpass
from time import perf_counter

from src.helpdesk.rag.documents import (
    load_policy_sources,
)

from src.helpdesk.rag.embeddings import (
    GeminiPolicyEmbeddings,
)

from src.helpdesk.rag.ingestion import (
    ingest_policy,
)


def main() -> None:

    sources = load_policy_sources()

    api_key = getpass(
        "Google Gemini API key: "
    )

    embeddings = GeminiPolicyEmbeddings(
        api_key=api_key
    )

    started_at = perf_counter()

    published_count = 0
    skipped_count = 0
    generated_count = 0
    reused_count = 0
    total_chunks = 0

    print("\nPolicy ingestion started")
    print("=" * 60)

    for source in sources:

        print(
            f"\nProcessing "
            f"{source.metadata.policy_code}..."
        )

        result = ingest_policy(
            source,
            embeddings,
        )

        if result.status == "published":
            published_count += 1

        elif result.status == "skipped":
            skipped_count += 1

        generated_count += (
            result.generated_embeddings
        )

        reused_count += (
            result.reused_embeddings
        )

        total_chunks += result.total_chunks

        print(
            f"Status: {result.status.upper()}"
        )

        print(
            f"Version: {result.version_number}"
        )

        print(
            f"Chunks: {result.total_chunks}"
        )

        print(
            f"Generated embeddings: "
            f"{result.generated_embeddings}"
        )

        print(
            f"Reused embeddings: "
            f"{result.reused_embeddings}"
        )

    elapsed = perf_counter() - started_at

    print("\n" + "=" * 60)

    print(
        f"Policies processed: {len(sources)}"
    )

    print(
        f"Policies published: {published_count}"
    )

    print(
        f"Policies skipped: {skipped_count}"
    )

    print(
        f"Total chunks: {total_chunks}"
    )

    print(
        f"New embeddings: {generated_count}"
    )

    print(
        f"Reused embeddings: {reused_count}"
    )

    print(
        f"Total latency: {elapsed:.2f}s"
    )

    print(
        "\nPolicy ingestion completed successfully!"
    )


if __name__ == "__main__":
    main()