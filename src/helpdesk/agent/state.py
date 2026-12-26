from dataclasses import dataclass
from datetime import datetime
from typing import TypedDict

from src.helpdesk.agent.router import Intent


@dataclass(frozen=True)
class TicketPreview:

    draft_id: str
    employee_id: str
    title: str
    description: str
    category: str
    priority: str
    expires_at: datetime


@dataclass(frozen=True)
class AgentResponse:

    status: str

    answer: str

    citations: tuple[str, ...] = ()

    tools_used: tuple[str, ...] = ()

    ticket_draft: TicketPreview | None = None

    # Readable policy names for the cited passages.
    sources: tuple[str, ...] = ()


class HelpdeskState(TypedDict, total=False):

    question: str

    safe_question: str

    authorized: bool

    intent: Intent

    response: AgentResponse