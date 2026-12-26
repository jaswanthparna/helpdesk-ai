import os
import math

from dotenv import load_dotenv

from langchain_google_genai import (
    ChatGoogleGenerativeAI,
)


def read_timeout(
    variable: str,
    default: float = 30.0,
) -> float:

    value = float(
        os.getenv(variable, str(default))
    )

    if not math.isfinite(value) or value <= 0:

        raise ValueError(
            f"{variable} must be a positive "
            "finite number."
        )

    return value


def create_chat_model() -> ChatGoogleGenerativeAI:

    load_dotenv()

    model_name = os.getenv(
        "GEMINI_CHAT_MODEL", ""
    ).strip()

    api_key = os.getenv(
        "GOOGLE_API_KEY", ""
    ).strip()

    if not model_name:

        raise RuntimeError(
            "GEMINI_CHAT_MODEL is not configured."
        )

    if not api_key:

        raise RuntimeError(
            "GOOGLE_API_KEY is not configured."
        )

    return ChatGoogleGenerativeAI(
        model=model_name,
        google_api_key=api_key,
        vertexai=False,
        timeout=read_timeout(
            "GEMINI_CHAT_TIMEOUT_SECONDS"
        ),
        max_retries=1,
    )