import pytest

from langchain_core.runnables import (
    Runnable,
    RunnableLambda,
    RunnableWithFallbacks,
)

from src.helpdesk.agent import model as model_module
from src.helpdesk.agent.router import classify_intent


class FakeGemini(RunnableLambda):

    def __init__(self, model, **options):

        super().__init__(lambda value: value)

        self.name = model

    # LangChain uses the return type to decide whether
    # the fallback model also gets the output schema.

    def with_structured_output(
        self,
        schema,
        method,
    ) -> Runnable:

        def answer(messages):

            if self.name == "overloaded":

                raise TimeoutError

            return {"intent": "out_of_scope"}

        return RunnableLambda(answer)


@pytest.mark.parametrize(
    ("fallback", "expected"),
    [
        ("available", "out_of_scope"),
        ("", "router_error"),
        ("overloaded", "router_error"),
    ],
)
def test_overloaded_model_uses_fallback(
    monkeypatch,
    fallback,
    expected,
):

    monkeypatch.setattr(
        model_module,
        "ChatGoogleGenerativeAI",
        FakeGemini,
    )

    monkeypatch.setenv("GEMINI_FALLBACK_MODEL", fallback)

    model = model_module.build_model("overloaded")

    assert classify_intent("Cricket?", model) == expected


def test_gemini_structured_output_keeps_fallback(monkeypatch):

    monkeypatch.setenv("GEMINI_FALLBACK_MODEL", "second")

    model = model_module.build_model(
        "first",
        google_api_key="fictional",
    )

    structured = model.with_structured_output(
        schema={"title": "Demo", "type": "object"},
        method="json_schema",
    )

    assert isinstance(structured, RunnableWithFallbacks)

    assert len(structured.fallbacks) == 1
