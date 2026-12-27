"""Connections of AI agents. Only a hash of each token is stored, so it is shown once."""

import hashlib
import secrets
from datetime import timedelta
from typing import Any, Literal

from django.utils import timezone
from pydantic import Field

from moneylamp.book.inputs import Input
from moneylamp.book.models import Agent, Book
from moneylamp.problems import Problem

Mode = Literal["read", "ask", "record"]
SEEN_EVERY = timedelta(minutes=1)


class AgentInput(Input):
    name: str = Field("My agent", min_length=1, max_length=40)
    mode: Mode = "record"
    days: int = Field(365, ge=1, le=365)


class AgentChange(Input):
    name: str | None = Field(None, min_length=1, max_length=40)
    mode: Mode | None = None


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create(book: Book, *, name: str, mode: Mode = "record", days: int = 365) -> tuple[Agent, str]:
    token = secrets.token_urlsafe(32)
    ends = timezone.now() + timedelta(days=days)
    agent = Agent.objects.create(
        book=book, name=name, mode=mode, token_hash=_hash(token), expires_at=ends
    )
    return agent, token


def get(book: Book, agent_id: int) -> Agent:
    agent = book.agents.filter(pk=agent_id, removed_at=None).first()
    if agent is None:
        raise Problem("This connection does not exist.", code="not_found", status=404)
    return agent


def change(agent: Agent, data: AgentChange) -> Agent:
    for name, value in data.model_dump(exclude_none=True).items():
        setattr(agent, name, value)
    agent.save()
    return agent


def remove(agent: Agent) -> None:
    """What it recorded stays, with its name."""
    agent.removed_at = timezone.now()
    agent.save(update_fields=["removed_at"])


def as_dict(agent: Agent) -> dict[str, Any]:
    names = ("id", "name", "mode", "created_at", "expires_at", "last_used_at")
    return {name: getattr(agent, name) for name in names}


def sign_in(header: str) -> Agent:
    """Find the agent that sent 'Authorization: Bearer …'."""
    kind, _, token = header.partition(" ")
    agent = None
    if kind.lower() == "bearer" and token:
        agents = Agent.objects.select_related("book").filter(book__user__is_active=True)
        agent = agents.filter(token_hash=_hash(token.strip()), removed_at=None).first()
    if agent is None:
        message = (
            "This agent is not connected. Make a connection in the app under Settings, Agents."
        )
        raise Problem(message, code="not_connected", status=401)
    now = timezone.now()
    if agent.expires_at <= now:
        message = f"This connection ended on {agent.expires_at.date()}. Make a new one in the app."
        raise Problem(message, code="ended", status=401)
    if agent.last_used_at is None or now - agent.last_used_at > SEEN_EVERY:
        agent.last_used_at = now
        agent.save(update_fields=["last_used_at"])
    return agent
