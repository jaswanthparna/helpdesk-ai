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


DEFAULT_FALLBACK_MODEL = "gemini-3.5-flash-lite"


def build_model(
    model_name: str,
    **options,
):
    """
    Create a Gemini model that switches to a second model
    when the first one is overloaded or unavailable.
    """

    fallback_name = os.getenv(
        "GEMINI_FALLBACK_MODEL",
        DEFAULT_FALLBACK_MODEL,
    ).strip()

    names = [model_name]

    if fallback_name and fallback_name != model_name:

        names.append(fallback_name)

    models = [
        ChatGoogleGenerativeAI(
            model=name,
            vertexai=False,
            max_retries=1,
            **options,
        )
        for name in names
    ]

    if len(models) == 1:

        return models[0]

    return models[0].with_fallbacks(models[1:])


def create_chat_model():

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

    return build_model(
        model_name,
        google_api_key=api_key,
        timeout=read_timeout(
            "GEMINI_CHAT_TIMEOUT_SECONDS",
            12.0,
        ),
    )
