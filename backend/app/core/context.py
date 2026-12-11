"""Request/worker context: who is acting and for which tenant.

The audit writer and the outbox read these, so every write knows its actor without
passing it through every function.
"""
from contextvars import ContextVar
from dataclasses import dataclass
import uuid

from app.core.config import get_settings


@dataclass
class Actor:
    type: str = "system"            # user | api | automation | sync | system
    id: uuid.UUID | None = None
    name: str = "سیستم"
    ip: str | None = None
    user_agent: str | None = None


_actor: ContextVar[Actor] = ContextVar("actor", default=Actor())
_tenant: ContextVar[uuid.UUID | None] = ContextVar("tenant", default=None)
_event_depth: ContextVar[int] = ContextVar("event_depth", default=0)


def current_actor() -> Actor:
    return _actor.get()


def set_actor(actor: Actor):
    return _actor.set(actor)


def current_tenant_id() -> uuid.UUID:
    return _tenant.get() or get_settings().default_tenant_id


def set_tenant(tenant_id: uuid.UUID):
    return _tenant.set(tenant_id)


def current_depth() -> int:
    return _event_depth.get()


def set_depth(depth: int):
    return _event_depth.set(depth)
