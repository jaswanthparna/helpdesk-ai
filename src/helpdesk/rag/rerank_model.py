import os

from dotenv import load_dotenv

from langchain_google_genai import (
    ChatGoogleGenerativeAI,
)

from src.helpdesk.agent.model import (
    read_timeout,
)


SUPPORTED_THINKING_LEVELS = {
    "minimal",
    "low",
    "medium",
    "high",
}


def create_rerank_model() -> ChatGoogleGenerativeAI:

    load_dotenv()

    api_key = os.getenv(
        "GOOGLE_API_KEY", ""
    ).strip()

    model_name = (
        os.getenv("GEMINI_RERANK_MODEL")
        or os.getenv("GEMINI_CHAT_MODEL")
        or ""
    ).strip()

    thinking_level = os.getenv(
        "GEMINI_RERANK_THINKING_LEVEL",
        "low",
    ).strip().lower()

    if not api_key:

        raise RuntimeError(
            "GOOGLE_API_KEY is not configured."
        )

    if not model_name:

        raise RuntimeError(
            "GEMINI_RERANK_MODEL is not configured."
        )

    if thinking_level not in SUPPORTED_THINKING_LEVELS:

        raise ValueError(
            "Invalid reranking thinking level."
        )

    return ChatGoogleGenerativeAI(
        model=model_name,
        google_api_key=api_key,
        vertexai=False,
        thinking_level=thinking_level,
        timeout=read_timeout(
            "GEMINI_RERANK_TIMEOUT_SECONDS"
        ),
        max_retries=1,
    )