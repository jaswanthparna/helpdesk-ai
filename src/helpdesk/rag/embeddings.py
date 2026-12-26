import math
import os

from dotenv import load_dotenv
from google import genai
from google.genai import types
from langchain_core.embeddings import Embeddings


class EmbeddingError(RuntimeError):
    """Raised when an embedding cannot be generated."""


class GeminiPolicyEmbeddings(Embeddings):
    """
    Gemini Embedding 2 adapter for LangChain.
    """

    def __init__(
        self,
        api_key: str | None = None,
    ) -> None:
        load_dotenv()

        self.model_name = os.getenv(
            "GEMINI_EMBEDDING_MODEL",
            "gemini-embedding-2",
        )

        self.dimension = int(
            os.getenv("EMBEDDING_DIMENSION", "768")
        )

        if self.model_name != "gemini-embedding-2":
            raise ValueError(
                "This adapter currently supports "
                "gemini-embedding-2 only."
            )

        api_key = api_key or os.getenv(
            "GOOGLE_API_KEY"
        )

        if not api_key:
            raise ValueError(
                "GOOGLE_API_KEY is not configured."
            )

        self.client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(
                # Milliseconds.
                timeout=int(
                    float(
                        os.getenv(
                            "GEMINI_EMBEDDING_TIMEOUT_SECONDS",
                            "10",
                        )
                    )
                    * 1000
                ),
            ),
        )

    def _embed(self, content: str) -> list[float]:
        if not content.strip():
            raise ValueError(
                "Embedding content cannot be empty."
            )

        response = self.client.models.embed_content(
            model=self.model_name,
            contents=content,
            config=types.EmbedContentConfig(
                output_dimensionality=self.dimension,
            ),
        )

        if not response.embeddings:
            raise EmbeddingError(
                "Gemini returned no embeddings."
            )

        if len(response.embeddings) != 1:
            raise EmbeddingError(
                "Unexpected embedding count."
            )

        values = response.embeddings[0].values

        if values is None:
            raise EmbeddingError(
                "Embedding values are missing."
            )

        vector = list(values)

        if len(vector) != self.dimension:
            raise EmbeddingError(
                f"Expected {self.dimension} dimensions, "
                f"received {len(vector)}."
            )

        if not all(
            math.isfinite(value) for value in vector
        ):
            raise EmbeddingError(
                "Embedding contains invalid values."
            )

        if math.hypot(*vector) == 0:
            raise EmbeddingError(
                "Embedding contains a zero vector."
            )

        return vector

    def embed_document(
        self,
        text: str,
        title: str = "Company Policy",
    ) -> list[float]:
        if not text.strip():
            raise ValueError(
                "Document cannot be empty."
            )

        content = (
            f"title: {title} | text: {text}"
        )

        return self._embed(content)

    def embed_documents(
        self,
        texts: list[str],
    ) -> list[list[float]]:
        return [
            self.embed_document(text)
            for text in texts
        ]

    def embed_query(
        self,
        text: str,
    ) -> list[float]:
        if not text.strip():
            raise ValueError(
                "Query cannot be empty."
            )

        content = (
            f"task: question answering | query: {text}"
        )

        return self._embed(content)