import os

from dataclasses import dataclass
from time import perf_counter

from src.helpdesk.agent.state import (
    AgentResponse,
)

from src.helpdesk.agent.graph import (
    build_helpdesk_graph,
)

from src.helpdesk.agent.model import (
    create_chat_model,
)

from src.helpdesk.agent.fast_router import (
    route_request,
)

from src.helpdesk.agent.handlers import (
    create_policy_handler,
    create_employee_handler,
)

from src.helpdesk.agent.mixed import (
    create_mixed_handler,
)

from src.helpdesk.agent.ticket_handler import (
    create_ticket_handler,
)

from src.helpdesk.agent.memory import (
    ConversationMemory,
    ResolvedQuestion,
)

from src.helpdesk.security.guardrails import (
    screen_question,
)

from src.helpdesk.security.sessions import (
    validate_session,
)

from src.helpdesk.rag.embeddings import (
    GeminiPolicyEmbeddings,
)

from src.helpdesk.rag.rerank_model import (
    create_rerank_model,
)


@dataclass(frozen=True)
class TurnResult:

    response: AgentResponse

    intent: str

    resolved_question: str

    context_used: bool

    latency_seconds: float


class HelpdeskRuntime:

    """
    Shared application runtime for CLI,
    Streamlit and voice interfaces.
    """

    def __init__(
        self,
        access_token: str,
        employee_id: str,
        graph,
        authorizer=validate_session,
    ) -> None:

        self._access_token = access_token

        self.employee_id = employee_id

        self._graph = graph

        self._authorizer = authorizer

        self._memory = ConversationMemory()

    def clear_memory(self) -> None:

        self._memory.clear()

    def _check_session(self) -> None:

        employee = self._authorizer(
            self._access_token
        )

        if employee.employee_id != self.employee_id:

            raise RuntimeError(
                "Authenticated employee mismatch."
            )

    def ask(
        self,
        question: str,
    ) -> TurnResult:

        started_at = perf_counter()

        def finish(
            response: AgentResponse,
            intent: str,
            resolved: ResolvedQuestion,
        ) -> TurnResult:

            return TurnResult(

                response=response,

                intent=intent,

                resolved_question=resolved.question,

                context_used=resolved.context_used,

                latency_seconds=(

                    perf_counter() - started_at
                ),
            )

        # Verify the session before using memory.

        try:

            self._check_session()

        except Exception:

            self.clear_memory()

            return finish(

                AgentResponse(

                    status="access_denied",

                    answer=(

                        "Your session is unavailable. "

                        "Please sign in again."
                    ),
                ),

                "blocked",

                ResolvedQuestion(question=""),
            )

        # Screen the original request before
        # performing contextual transformations.

        try:

            safe_question = screen_question(
                question
            )

        except Exception:

            safe_question = None

        if not safe_question:

            self.clear_memory()

            return finish(

                AgentResponse(

                    status="blocked",

                    answer=(

                        "I cannot process this request."
                    ),
                ),

                "blocked",

                ResolvedQuestion(question=""),
            )

        resolved = self._memory.resolve(
            safe_question
        )

        try:

            # The graph applies guardrails again
            # to the context-resolved request.

            result = self._graph.invoke(

                {

                    "question": resolved.question,
                }
            )

            response = result["response"]

            intent = result.get(

                "intent",

                "blocked",
            )

        except Exception:

            self.clear_memory()

            return finish(

                AgentResponse(

                    status="service_error",

                    answer=(

                        "The requested service "

                        "is temporarily unavailable."
                    ),
                ),

                "blocked",

                ResolvedQuestion(question=""),
            )

        # Revalidate the employee session
        # before delivering the result.

        try:

            self._check_session()

        except Exception:

            self.clear_memory()

            return finish(

                AgentResponse(

                    status="access_denied",

                    answer=(

                        "Your session is unavailable. "

                        "Please sign in again."
                    ),
                ),

                "blocked",

                ResolvedQuestion(question=""),
            )

        self._memory.remember(

            question=resolved.question,

            intent=intent,

            response=response,
        )

        return finish(

            response,

            intent,

            resolved,
        )


def create_helpdesk_runtime(
    access_token: str,
) -> HelpdeskRuntime:

    """
    Initialize all agent services for
    one authenticated employee session.

    The Gemini API key is application-level
    configuration, not conversational data.
    """

    authenticated = validate_session(
        access_token
    )

    api_key = os.getenv(
        "GOOGLE_API_KEY",
        "",
    ).strip()

    if not api_key:

        raise RuntimeError(
            "GOOGLE_API_KEY is not configured."
        )

    model = create_chat_model()

    embeddings = GeminiPolicyEmbeddings(

        api_key=api_key,
    )

    policy_handler = create_policy_handler(

        access_token=access_token,

        embeddings=embeddings,

        rerank_model=create_rerank_model(),

        generation_model=model,

        verification_model=create_chat_model(),
    )

    employee_handler = create_employee_handler(

        access_token=access_token,

        employee_id=authenticated.employee_id,
    )

    mixed_handler = create_mixed_handler(

        policy_handler=policy_handler,

        employee_handler=employee_handler,
    )

    ticket_handler = create_ticket_handler(

        access_token=access_token,

        employee_id=authenticated.employee_id,
    )

    graph = build_helpdesk_graph(

        authorize=lambda: validate_session(
            access_token
        ),

        screen_question=screen_question,

        route_question=lambda question: (

            route_request(

                question,

                model,
            )
        ),

        policy_handler=policy_handler,

        employee_handler=employee_handler,

        mixed_handler=mixed_handler,

        ticket_handler=ticket_handler,
    )

    return HelpdeskRuntime(

        access_token=access_token,

        employee_id=authenticated.employee_id,

        graph=graph,
    )