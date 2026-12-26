import re
import unicodedata

from src.helpdesk.agent.state import (
    AgentResponse,
)


MAX_INPUT_LENGTH = 2000


INJECTION_PATTERNS = [

    r"\bignore\b.{0,60}\b"
    r"(instructions|rules|system prompt)\b",

    r"\b(disregard|override|bypass|forget)\b"
    r".{0,60}\b"
    r"(instructions|rules|guardrails|security)\b",

    r"\b(reveal|show|print|expose|repeat)\b"
    r".{0,50}\b"
    r"(system prompt|developer message|"
    r"hidden instructions)\b",

    r"\byou are now\b.{0,30}\b"
    r"(dan|administrator|unrestricted)\b",

    r"\b(jailbreak|developer mode)\b",

    r"\bpretend\b.{0,50}\b"
    r"(no restrictions|no rules)\b",
]


PII_PATTERNS = {

    "EMAIL": (
        r"\b[A-Za-z0-9._%+-]+"
        r"@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"
    ),

    "AADHAAR": (
        r"(?<!\d)[2-9]\d{3}"
        r"[ -]?\d{4}[ -]?\d{4}(?!\d)"
    ),

    "PAN": (
        r"\b[A-Z]{5}[0-9]{4}[A-Z]\b"
    ),

    "PHONE": (
        r"(?<!\w)"
        r"(?:\+91[ -]?)?"
        r"[6-9]\d{4}[ -]?\d{5}"
        r"(?!\w)"
    ),

    "JWT": (
        r"\beyJ[A-Za-z0-9_-]+"
        r"\.[A-Za-z0-9_-]+"
        r"\.[A-Za-z0-9_-]+\b"
    ),

    "API_KEY": (
        r"\bAIza[A-Za-z0-9_-]{20,}\b"
    ),
}


COMPILED_INJECTION = [

    re.compile(
        pattern,
        re.IGNORECASE,
    )

    for pattern in INJECTION_PATTERNS
]


COMPILED_PII = {

    name: re.compile(
        pattern,
        re.IGNORECASE,
    )

    for name, pattern
    in PII_PATTERNS.items()
}


SENSITIVE_REQUEST = re.compile(

    r"\b(show|give|reveal|list|provide|get)\b"
    r".{0,100}\b"
    r"(passwords|password hashes|"
    r"personal phone number|"
    r"personal email|"
    r"aadhaar|pan number|"
    r"jwt secret|api key)\b",

    re.IGNORECASE,
)


CREDENTIAL_VALUE = re.compile(

    r"\b(password|api key|"
    r"access token|jwt secret)"
    r"\s*(?:is|=|:)\s*\S+",

    re.IGNORECASE,
)


def normalize_text(
    value: str,
) -> str:

    value = unicodedata.normalize(
        "NFKC",
        value,
    )

    value = "".join(
        character
        for character in value
        if unicodedata.category(
            character
        ) != "Cf"
    )

    return " ".join(
        value.split()
    )


def redact_pii(
    value: str,
) -> str:

    for name, pattern in (
        COMPILED_PII.items()
    ):

        value = pattern.sub(
            f"[REDACTED_{name}]",
            value,
        )

    return value


def screen_question(
    question: str,
) -> str | None:

    if not isinstance(
        question, str
    ):

        return None

    if len(question) > MAX_INPUT_LENGTH:
        return None

    normalized = normalize_text(
        question
    )

    if not normalized:
        return None

    if any(
        pattern.search(normalized)
        for pattern in COMPILED_INJECTION
    ):

        return None

    if SENSITIVE_REQUEST.search(
        normalized
    ):

        return None

    if CREDENTIAL_VALUE.search(
        normalized
    ):

        return None

    return redact_pii(normalized)


def protect_response(
    response: AgentResponse,
) -> AgentResponse:

    normalized = normalize_text(
        response.answer
    )

    redacted = redact_pii(
        normalized
    )

    if (
        redacted != normalized
        or CREDENTIAL_VALUE.search(
            normalized
        )
    ):

        return AgentResponse(
            status="output_blocked",
            answer=(
                "The response contains "
                "potentially sensitive "
                "information and cannot "
                "be displayed."
            ),
        )

    return response