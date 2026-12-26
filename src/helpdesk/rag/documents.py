import hashlib
import json

from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    TypeAdapter,
)


PROJECT_ROOT = Path(__file__).resolve().parents[3]

POLICY_DIRECTORY = PROJECT_ROOT / "policies"


class PolicyMetadata(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
    )

    policy_code: str = Field(
        min_length=1,
        max_length=60,
        pattern=r"^[A-Z]+-[A-Z0-9-]+$",
    )

    category: Literal["hr", "it"]

    title: str = Field(
        min_length=1,
        max_length=255,
    )

    version_number: int = Field(gt=0)

    effective_date: date

    source_path: str = Field(
        min_length=1,
        max_length=500,
    )

    required_permission: str = Field(
        default="policy:read",
        min_length=1,
        max_length=80,
    )


@dataclass(frozen=True)
class PolicySource:
    metadata: PolicyMetadata
    raw_text: str
    content_hash: str


def calculate_hash(content: str) -> str:
    return hashlib.sha256(
        content.encode("utf-8")
    ).hexdigest()


def load_policy_sources(
    directory: Path = POLICY_DIRECTORY,
) -> list[PolicySource]:
    directory = directory.resolve()

    manifest_path = directory / "manifest.json"

    manifest_data = json.loads(
        manifest_path.read_text(
            encoding="utf-8-sig"
        )
    )

    metadata_list = TypeAdapter(
        list[PolicyMetadata]
    ).validate_python(manifest_data)

    if not metadata_list:
        raise ValueError(
            "Policy manifest cannot be empty."
        )

    sources: list[PolicySource] = []
    seen_codes: set[str] = set()

    for metadata in metadata_list:
        if metadata.policy_code in seen_codes:
            raise ValueError(
                f"Duplicate policy code: "
                f"{metadata.policy_code}"
            )

        seen_codes.add(
            metadata.policy_code
        )

        file_path = (
            directory / metadata.source_path
        ).resolve()

        if not file_path.is_relative_to(directory):
            raise ValueError(
                "Policy path is outside the "
                "approved policy directory."
            )

        if file_path.suffix.lower() != ".md":
            raise ValueError(
                "Only Markdown policies "
                "are currently supported."
            )

        raw_text = file_path.read_text(
            encoding="utf-8-sig"
        ).strip()

        if not raw_text:
            raise ValueError(
                f"Empty policy: "
                f"{metadata.policy_code}"
            )

        sources.append(
            PolicySource(
                metadata=metadata,
                raw_text=raw_text,
                content_hash=calculate_hash(
                    raw_text
                ),
            )
        )

    return sources