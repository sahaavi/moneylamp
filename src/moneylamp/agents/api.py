"""Connecting agents and removing them. Only a signed-in person can do this, never an agent."""

from django.conf import settings
from django.http import HttpRequest
from ninja import Router

from moneylamp.agents import connections
from moneylamp.book.api import book_of
from moneylamp.people.services import check_recent_sign_in

router = Router()


@router.get("agents")
def list_agents(request: HttpRequest):
    agents = book_of(request).agents.filter(removed_at=None).order_by("-id")
    return {"agents": [connections.as_dict(agent) for agent in agents]}


@router.post("agents")
def create_agent(request: HttpRequest, data: connections.AgentInput):
    book = book_of(request)
    check_recent_sign_in(request)
    agent, token = connections.create(book, **data.model_dump())
    return connections.as_dict(agent) | {"token": token, "url": f"{settings.APP_URL}/mcp"}


@router.patch("agents/{int:agent_id}")
def change_agent(request: HttpRequest, agent_id: int, data: connections.AgentChange):
    agent = connections.get(book_of(request), agent_id)
    if data.mode not in {None, "read", agent.mode}:
        check_recent_sign_in(request)
    return connections.as_dict(connections.change(agent, data))


@router.delete("agents/{int:agent_id}")
def remove_agent(request: HttpRequest, agent_id: int):
    connections.remove(connections.get(book_of(request), agent_id))
    return {"removed": True}
