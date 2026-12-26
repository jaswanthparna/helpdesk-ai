from src.helpdesk.rag.documents import (
    load_policy_sources,
)

from src.helpdesk.rag.chunking import (
    split_policy,
)


def main() -> None:

    sources = load_policy_sources()

    total_chunks = 0

    print("\nPolicy knowledge base")
    print("=" * 60)

    for source in sources:

        chunks = split_policy(source)

        total_chunks += len(chunks)

        metadata = source.metadata

        print(f"\nPolicy: {metadata.title}")

        print(
            f"Code: {metadata.policy_code}"
        )

        print(
            f"Version: {metadata.version_number}"
        )

        print(
            f"Document hash: "
            f"{source.content_hash[:16]}..."
        )

        print(
            f"Chunks generated: {len(chunks)}"
        )

        for chunk in chunks:

            print(
                f"\n  Chunk {chunk.chunk_index}: "
                f"{chunk.section_title}"
            )

            print(
                f"  Characters: {len(chunk.content)}"
            )

            print(
                f"  Preview: "
                f"{chunk.content[:100]}..."
            )

    print("\n" + "=" * 60)

    print(
        f"Total policies: {len(sources)}"
    )

    print(
        f"Total chunks: {total_chunks}"
    )

    print(
        "\nPolicy loading and chunking successful!"
    )


if __name__ == "__main__":
    main()