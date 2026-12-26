import math

from dataclasses import dataclass
from datetime import date
from typing import Protocol

from sqlalchemy import select, text

from src.helpdesk.database.connection import SessionLocal

from src.helpdesk.database.models import (
    Permission,
    PolicyDocument,
    PolicyVersion,
    PolicyChunk,
)

from src.helpdesk.rag.documents import PolicySource

from src.helpdesk.rag.chunking import (
    CHUNKING_PROFILE,
    split_policy,
)


EMBEDDING_PROFILE = (
    f"gemini-qa-v1:{CHUNKING_PROFILE}"
)


class IngestionError(RuntimeError):
    """Raised when policy ingestion is invalid."""


class EmbeddingProvider(Protocol):
    model_name: str
    dimension: int

    def embed_document(
        self,
        text: str,
        title: str,
    ) -> list[float]:
        ...


@dataclass(frozen=True)
class IngestionResult:
    policy_code: str
    version_number: int
    status: str
    total_chunks: int
    generated_embeddings: int
    reused_embeddings: int


def validate_vector(
    vector: list[float],
    dimension: int,
) -> None:

    if len(vector) != dimension:
        raise IngestionError(
            "Invalid embedding dimension."
        )

    if not all(
        math.isfinite(value)
        for value in vector
    ):
        raise IngestionError(
            "Embedding contains invalid values."
        )

    if math.hypot(*vector) == 0:
        raise IngestionError(
            "Zero embeddings are not supported."
        )


def ingest_policy(
    source: PolicySource,
    embeddings: EmbeddingProvider,
) -> IngestionResult:

    metadata = source.metadata

    if embeddings.dimension != 768:
        raise IngestionError(
            "Database requires 768-dimensional vectors."
        )

    if metadata.effective_date > date.today():
        raise IngestionError(
            "Future-effective policy cannot "
            "be published yet."
        )

    chunks = split_policy(source)

    with SessionLocal() as session:

        with session.begin():

            # Prevent simultaneous ingestion
            # of the same policy by this service.

            session.execute(
                text(
                    """
                    SELECT pg_advisory_xact_lock(
                        hashtextextended(
                            :policy_key,
                            0
                        )
                    )
                    """
                ),
                {
                    "policy_key": (
                        f"policy-ingestion:"
                        f"{metadata.policy_code}"
                    )
                },
            )

            permission = session.get(
                Permission,
                metadata.required_permission,
            )

            if permission is None:
                raise IngestionError(
                    "Unknown policy permission."
                )

            document = session.scalar(
                select(PolicyDocument).where(
                    PolicyDocument.policy_code
                    == metadata.policy_code
                )
            )

            if document is None:

                document = PolicyDocument(
                    policy_code=metadata.policy_code,
                    category=metadata.category,
                )

                session.add(document)

                session.flush()

            elif document.category != metadata.category:

                raise IngestionError(
                    "Existing policy category "
                    "cannot be changed."
                )

            versions = session.scalars(
                select(PolicyVersion)
                .where(
                    PolicyVersion.document_id
                    == document.id
                )
                .order_by(
                    PolicyVersion.version_number.desc()
                )
            ).all()

            existing_version = next(
                (
                    version
                    for version in versions
                    if version.version_number
                    == metadata.version_number
                ),
                None,
            )

            published_version = next(
                (
                    version
                    for version in versions
                    if version.status == "published"
                ),
                None,
            )

            if existing_version is not None:

                unchanged = (
                    existing_version.content_hash
                    == source.content_hash

                    and existing_version.title
                    == metadata.title

                    and existing_version.effective_date
                    == metadata.effective_date

                    and existing_version.source_path
                    == metadata.source_path

                    and existing_version.required_permission
                    == metadata.required_permission

                    and existing_version.embedding_model
                    == embeddings.model_name

                    and existing_version.embedding_dimension
                    == embeddings.dimension

                    and existing_version.embedding_profile
                    == EMBEDDING_PROFILE
                )

                if not unchanged:
                    raise IngestionError(
                        "Existing policy version has "
                        "different content or metadata. "
                        "Increment the version number."
                    )

                if existing_version.status != "published":
                    raise IngestionError(
                        "Existing version is not published. "
                        "Use a new version number."
                    )

                stored_chunks = session.scalars(
                    select(PolicyChunk)
                    .where(
                        PolicyChunk.version_id
                        == existing_version.id
                    )
                    .order_by(
                        PolicyChunk.chunk_index
                    )
                ).all()

                expected_chunks = [
                    (
                        chunk.chunk_index,
                        chunk.section_title,
                        chunk.content_hash,
                        chunk.content,
                    )
                    for chunk in chunks
                ]

                actual_chunks = [
                    (
                        chunk.chunk_index,
                        chunk.section_title,
                        chunk.content_hash,
                        chunk.content,
                    )
                    for chunk in stored_chunks
                ]

                if actual_chunks != expected_chunks:
                    raise IngestionError(
                        "Stored chunks do not match "
                        "the expected policy sections."
                    )

                return IngestionResult(
                    policy_code=metadata.policy_code,
                    version_number=metadata.version_number,
                    status="skipped",
                    total_chunks=len(chunks),
                    generated_embeddings=0,
                    reused_embeddings=0,
                )

            if (
                versions
                and metadata.version_number
                <= versions[0].version_number
            ):
                raise IngestionError(
                    "Policy version must be newer "
                    "than existing versions."
                )

            # Reuse previous vectors when the
            # content, heading and embedding
            # configuration are unchanged.

            cached_embeddings: dict[
                str, list[float]
            ] = {}

            previous_chunks = session.scalars(
                select(PolicyChunk)
                .join(
                    PolicyVersion,
                    PolicyVersion.id
                    == PolicyChunk.version_id,
                )
                .where(
                    PolicyVersion.document_id
                    == document.id,

                    PolicyVersion.embedding_model
                    == embeddings.model_name,

                    PolicyVersion.embedding_dimension
                    == embeddings.dimension,

                    PolicyVersion.embedding_profile
                    == EMBEDDING_PROFILE,
                )
            ).all()

            for previous_chunk in previous_chunks:

                vector = [
                    float(value)
                    for value in previous_chunk.embedding
                ]

                validate_vector(
                    vector,
                    embeddings.dimension,
                )

                cached_embeddings[
                    previous_chunk.content_hash
                ] = vector

            new_version = PolicyVersion(
                document_id=document.id,
                version_number=metadata.version_number,
                title=metadata.title,
                status="draft",
                effective_date=metadata.effective_date,
                source_path=metadata.source_path,
                content_hash=source.content_hash,
                raw_text=source.raw_text,
                required_permission=(
                    metadata.required_permission
                ),
                embedding_model=embeddings.model_name,
                embedding_dimension=embeddings.dimension,
                embedding_profile=EMBEDDING_PROFILE,
            )

            session.add(new_version)

            session.flush()

            generated_count = 0

            reused_count = 0

            for chunk in chunks:

                vector = cached_embeddings.get(
                    chunk.content_hash
                )

                if vector is None:

                    vector = embeddings.embed_document(
                        text=chunk.content,
                        title=chunk.section_title,
                    )

                    generated_count += 1

                else:
                    reused_count += 1

                validate_vector(
                    vector,
                    embeddings.dimension,
                )

                cached_embeddings[
                    chunk.content_hash
                ] = vector

                session.add(
                    PolicyChunk(
                        version_id=new_version.id,
                        chunk_index=chunk.chunk_index,
                        section_title=chunk.section_title,
                        content=chunk.content,
                        content_hash=chunk.content_hash,
                        page_number=chunk.page_number,
                        embedding=vector,
                    )
                )

            session.flush()

            # Archive the old version only
            # after storing all new chunks.

            if published_version is not None:

                published_version.status = "archived"

                session.flush()

            new_version.status = "published"

            session.flush()

            return IngestionResult(
                policy_code=metadata.policy_code,
                version_number=metadata.version_number,
                status="published",
                total_chunks=len(chunks),
                generated_embeddings=generated_count,
                reused_embeddings=reused_count,
            )