import os

from dataclasses import dataclass

from src.helpdesk.rag.retriever import (
    RetrievedChunk,
)


@dataclass(frozen=True)
class ExtractiveEvidence:

    chunk: RetrievedChunk

    answer: str


# These mappings identify known policy sections.
# Policy answers are NEVER hardcoded here.

KNOWN_POLICY_SECTIONS = {

    "can i transfer unused vacation days to next year": (

        "HR-LEAVE",

        "Annual Leave Policy > 4.2 Carry-forward",
    ),

    "what is the annual leave carry-forward limit and what conditions or exceptions apply": (

        "HR-LEAVE",

        "Annual Leave Policy > 4.2 Carry-forward",
    ),

    "how many annual leave days do employees get": (

        "HR-LEAVE",

        "Annual Leave Policy > 2. Leave entitlements",
    ),

    "how do i reset my forgotten vpn password": (

        "IT-VPN",

        "IT Access and VPN Policy > 3. Password reset procedure",
    ),

    "how do i reset my vpn password": (

        "IT-VPN",

        "IT Access and VPN Policy > 3. Password reset procedure",
    ),

    "when can i replace my company laptop": (

        "IT-ASSETS",

        "IT Asset and Support Policy > 3. Laptop replacement",
    ),

    "how long do i have to submit my expense reimbursement claim": (

        "HR-EXPENSE",

        "Expense Reimbursement Policy > 3. Claim submission",
    ),
}


def normalize_query(
    question: str,
) -> str:

    return " ".join(

        question.lower().strip().split()

    ).rstrip("?.!")


def extract_policy_evidence(
    question: str,
    candidates: list[RetrievedChunk],
) -> ExtractiveEvidence | None:

    enabled = (

        os.getenv(
            "RAG_EXTRACTIVE_FALLBACK_ENABLED",
            "false",
        ).strip().lower()

        == "true"
    )

    if not enabled:

        return None

    target = KNOWN_POLICY_SECTIONS.get(

        normalize_query(question)
    )

    if target is None:

        return None

    policy_code, section_title = target

    matches = [

        chunk

        for chunk in candidates

        if (

            chunk.policy_code == policy_code

            and chunk.section_title == section_title
        )
    ]

    # Abstain if the expected section is missing
    # or available evidence is ambiguous.

    if len(matches) != 1:

        return None

    chunk = matches[0]

    content = chunk.content.strip()

    if not content or len(content) > 1500:

        return None

    if not chunk.citation_id:

        return None

    answer = (

        "The AI generation service is temporarily "
        "unavailable. Here is the relevant company "
        "policy excerpt:\n\n"

        f"{content}\n\n"

        f"[{chunk.citation_id}]"
    )

    # Apply the existing output protection.
    # Do not release a modified or blocked excerpt.

    from src.helpdesk.agent.state import (
        AgentResponse,
    )

    from src.helpdesk.security.guardrails import (
        protect_response,
    )

    protected = protect_response(

        AgentResponse(

            status="supported",

            answer=answer,
        )
    )

    if (

        protected.status != "supported"

        or protected.answer != answer
    ):

        return None

    return ExtractiveEvidence(

        chunk=chunk,

        answer=answer,
    )