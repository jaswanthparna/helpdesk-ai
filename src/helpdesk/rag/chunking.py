import re

from dataclasses import dataclass

from langchain_text_splitters import (
    RecursiveCharacterTextSplitter,
)

from src.helpdesk.rag.documents import (
    PolicySource,
    calculate_hash,
)


CHUNK_SIZE = 1200

CHUNK_OVERLAP = 150

CHUNKING_PROFILE = "markdown-sections-v1"


@dataclass(frozen=True)
class PolicyChunkData:
    chunk_index: int
    section_title: str
    content: str
    content_hash: str
    page_number: int | None = None


def split_policy(
    source: PolicySource,
) -> list[PolicyChunkData]:

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=CHUNK_SIZE,
        chunk_overlap=CHUNK_OVERLAP,
        length_function=len,
        separators=[
            "\n\n",
            "\n",
            ". ",
            " ",
            "",
        ],
    )

    sections: list[tuple[str, str]] = []

    heading_stack: list[tuple[int, str]] = []

    current_lines: list[str] = []

    def flush_section() -> None:
        content = "\n".join(
            current_lines
        ).strip()

        if not content:
            return

        heading_path = " > ".join(
            title
            for _, title in heading_stack
        )

        section_title = (
            heading_path
            or source.metadata.title
        )

        sections.append(
            (section_title, content)
        )

        current_lines.clear()

    for line in source.raw_text.splitlines():

        heading = re.match(
            r"^(#{1,6})\s+(.+?)\s*$",
            line,
        )

        if heading:
            flush_section()

            level = len(heading.group(1))

            title = heading.group(2).strip()

            while (
                heading_stack
                and heading_stack[-1][0] >= level
            ):
                heading_stack.pop()

            heading_stack.append(
                (level, title)
            )

        else:
            current_lines.append(line)

    flush_section()

    chunks: list[PolicyChunkData] = []

    for section_title, section_content in sections:

        if len(section_title) > 500:
            raise ValueError(
                "Policy heading exceeds "
                "the database limit."
            )

        parts = splitter.split_text(
            section_content
        )

        for part in parts:
            part = part.strip()

            if not part:
                continue

            chunks.append(
                PolicyChunkData(
                    chunk_index=len(chunks),
                    section_title=section_title,
                    content=part,
                    content_hash=calculate_hash(
                        f"{section_title}\n{part}"
                    ),
                )
            )

    if not chunks:
        raise ValueError(
            "No searchable chunks generated."
        )

    return chunks