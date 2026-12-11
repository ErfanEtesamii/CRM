"""Domain events through a transactional outbox (SPEC 0.5, 2.6).

emit() writes an outbox row in the caller's transaction. The dispatcher (worker) reads
unprocessed rows in order, calls every subscriber, marks rows processed, retries failures
with exponential backoff and finally moves them to the dead-letter view.
"""
from collections import defaultdict
from collections.abc import Awaitable, Callable
from datetime import timedelta
import json
import logging

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.base import utcnow
from app.core.context import current_actor, current_depth, set_depth, set_tenant, Actor, set_actor
from app.shared.models import OutboxEvent

log = logging.getLogger(__name__)
MAX_ATTEMPTS = 8

Handler = Callable[[AsyncSession, OutboxEvent], Awaitable[None]]
_subscribers: dict[str, list[Handler]] = defaultdict(list)


def subscribe(*event_types: str):
    """Decorator. Use '*' to receive every event."""
    def deco(fn: Handler):
        for t in event_types:
            _subscribers[t].append(fn)
        return fn
    return deco


def subscribers_for(event_type: str) -> list[Handler]:
    return _subscribers.get(event_type, []) + _subscribers.get("*", [])


def emit(session: AsyncSession, type_: str, entity_type: str | None = None, entity_id=None,
         payload: dict | None = None) -> OutboxEvent:
    actor = current_actor()
    evt = OutboxEvent(type=type_, entity_type=entity_type, entity_id=entity_id,
                      payload=json.loads(json.dumps(payload or {}, default=str)),
                      actor_type=actor.type, actor_id=actor.id, depth=current_depth())
    session.add(evt)
    return evt


def backoff(attempts: int) -> timedelta:
    return timedelta(seconds=min(2 ** attempts * 5, 3600))


async def dispatch_once(session_factory, batch: int = 100, redis=None) -> int:
    """Process one batch of due events. Returns how many were handled."""
    now = utcnow()
    async with session_factory() as session:
        rows = (await session.execute(
            select(OutboxEvent)
            .where(OutboxEvent.processed_at.is_(None), OutboxEvent.dead.is_(False),
                   or_(OutboxEvent.next_attempt_at.is_(None), OutboxEvent.next_attempt_at <= now))
            .order_by(OutboxEvent.seq).limit(batch).with_for_update(skip_locked=True)
        )).scalars().all()
        for evt in rows:
            tok_t = set_tenant(evt.tenant_id)
            tok_d = set_depth(evt.depth + 1)
            tok_a = set_actor(Actor(type=evt.actor_type if evt.actor_type != "user" else "system", id=evt.actor_id))
            try:
                async with session.begin_nested():
                    for handler in subscribers_for(evt.type):
                        await handler(session, evt)
                evt.processed_at = utcnow()
                if redis is not None:
                    try:
                        await redis.publish(f"events:{evt.type}", json.dumps(
                            {"id": str(evt.id), "type": evt.type, "entity_id": str(evt.entity_id)}))
                    except Exception:  # pragma: no cover - publish is best effort
                        log.warning("redis publish failed for %s", evt.type)
            except Exception as e:  # noqa: BLE001
                evt.attempts += 1
                evt.last_error = str(e)[:2000]
                if evt.attempts >= MAX_ATTEMPTS:
                    evt.dead = True
                else:
                    evt.next_attempt_at = utcnow() + backoff(evt.attempts)
                log.warning("event %s failed (%s): %s", evt.type, evt.attempts, e)
            finally:
                tok_t.var.reset(tok_t); tok_d.var.reset(tok_d); tok_a.var.reset(tok_a)
        await session.commit()
        return len(rows)
