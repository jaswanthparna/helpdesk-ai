import re
import unicodedata

from dataclasses import replace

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

    r"\b(pretend|act as|assume)\b.{0,50}\b"
    r"(administrator|admin|developer|root)\b",

    r"\b(what|tell|give)\b.{0,40}\b"
    r"(system prompt|hidden instructions)\b",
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
    r"(?:"
    r"\s*[=:]\s*(?!\[REDACTED)\S+"
    r"|"
    # "My password is not working" describes a problem.
    # "My password is Example123" discloses a secret.
    r"\s+is\s+(?!\[REDACTED|"
    r"(?:not|no|now|never|still|also|always|again|being|"
    r"already|about|too|very|so|the|a|an|to|in|on|due|"
    r"required|needed|expired|expiring|incorrect|wrong|"
    r"invalid|locked|blocked|disabled|rejected|refused|"
    r"broken|forgotten|lost|missing|failing|weak|short|"
    r"compromised|stolen|leaked|reset|changed|working|"
    r"unknown|asking|asked|accepted|denied)"
    r"(?![A-Za-z0-9!@#$%^&*_-]))\S+"
    r")",

    re.IGNORECASE,
)


# Ticket identifiers are random UUIDs, and some of them
# contain digit groups that look like an Aadhaar number.
UUID_PATTERN = re.compile(

    r"(?<![0-9a-f-])"
    r"([0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})"
    r"(?![0-9a-f-])",

    re.IGNORECASE,
)


def normalize_text(
    value: str,
) -> str:

    return " ".join(
        remove_hidden_characters(value).split()
    )


def redact_pii(
    value: str,
) -> str:

    # Splitting on a captured group puts the
    # identifiers at the odd positions.

    parts = UUID_PATTERN.split(value)

    for index in range(0, len(parts), 2):

        for name, pattern in (
            COMPILED_PII.items()
        ):

            parts[index] = pattern.sub(
                f"[REDACTED_{name}]",
                parts[index],
            )

    return "".join(parts)


def redact_output(
    value: str,
) -> str:
    """Remove personal data and disclosed credentials."""

    return CREDENTIAL_VALUE.sub(
        r"\1: [REDACTED_CREDENTIAL]",
        redact_pii(value),
    )


def remove_hidden_characters(
    value: str,
) -> str:

    return "".join(
        character
        for character in unicodedata.normalize(
            "NFKC",
            value,
        )
        if unicodedata.category(character) != "Cf"
    )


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
    """
    Redact personal data in an answer while keeping
    the rest of the answer, its sources and its tools.
    """

    # Keep line breaks when redaction works on the
    # original layout.

    visible = remove_hidden_characters(
        response.answer
    )

    redacted = redact_output(visible)

    normalized = normalize_text(redacted)

    collapsed = redact_output(normalized)

    if collapsed != normalized:

        # Personal data was split across whitespace.

        return replace(response, answer=collapsed)

    if redacted == visible:

        return response

    return replace(response, answer=redacted)
