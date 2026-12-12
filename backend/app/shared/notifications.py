"""Notifications (SPEC 2.7): in-app rows plus optional Telegram/Bale/email delivery.

Channel transports are pluggable; the Telegram/Bale bot framework itself is Part 7, so
until then those channels are recorded as pending in `delivered` and sent by the bot
worker once it exists.
"""
from collections.abc import Awaitable, Callable
import uuid

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.base import utcnow
from app.shared.models import Notification

CATEGORIES = {
    "assigned_to_me": "واگذارشده به من", "mention": "نام‌بردن از من", "related": "مرتبط با من",
    "activity_note": "فعالیت‌ها و یادداشت‌ها", "system": "سیستمی", "security": "امنیتی",
}
TABS = {
    "all": None, "unread": None, "assigned_to_me": ["assigned_to_me"], "comments": ["mention"],
    "related": ["related"], "activities": ["activity_note"], "system": ["system"], "security": ["security"],
}
IMPORTANT_BY_DEFAULT = {"assigned_to_me", "mention"}

Transport = Callable[[object, Notification], Awaitable[bool]]
TRANSPORTS: dict[str, Transport] = {}
# Part 7: important notifications (assigned to me, mentions) also go to the user's linked bots, in real time.
IMPORTANT_HOOKS: list[Callable[[object, Notification], Awaitable[list[str]]]] = []


def register_transport(channel: str, fn: Transport):
    TRANSPORTS[channel] = fn


async def notify(session: AsyncSession, user, category: str, title: str, body: str | None = None,
                 link: str | None = None, important: bool | None = None) -> Notification:
    if category not in CATEGORIES:
        raise ValueError(category)
    n = Notification(user_id=user.id, category=category, title=title, body=body, link=link,
                     important=category in IMPORTANT_BY_DEFAULT if important is None else important,
                     delivered=["inapp"])
    session.add(n)
    prefs = (user.settings or {}).get("notify_channels", {}).get(category, [])
    for ch in prefs:
        fn = TRANSPORTS.get(ch)
        if fn is None:
            n.delivered = [*n.delivered, f"{ch}:pending"]
            continue
        ok = await fn(user, n)
        n.delivered = [*n.delivered, ch if ok else f"{ch}:failed"]
    if n.important:
        for hook in IMPORTANT_HOOKS:
            sent = await hook(user, n)
            n.delivered = [*n.delivered, *[c for c in sent if c not in n.delivered]]
    return n


def tab_filter(stmt, tab: str):
    if tab == "unread":
        return stmt.where(Notification.read_at.is_(None))
    if tab == "important":
        return stmt.where(Notification.important.is_(True))
    cats = TABS.get(tab)
    return stmt.where(Notification.category.in_(cats)) if cats else stmt


async def list_for(session: AsyncSession, user_id: uuid.UUID, tab: str = "all", limit: int = 50, before=None):
    stmt = select(Notification).where(Notification.user_id == user_id)
    stmt = tab_filter(stmt, tab)
    if before:
        stmt = stmt.where(Notification.created_at < before)
    return (await session.execute(stmt.order_by(Notification.created_at.desc()).limit(limit))).scalars().all()


async def unread_count(session: AsyncSession, user_id) -> dict:
    rows = (await session.execute(
        select(Notification.important, func.count()).where(Notification.user_id == user_id,
                                                           Notification.read_at.is_(None))
        .group_by(Notification.important))).all()
    total = sum(c for _, c in rows)
    important = sum(c for imp, c in rows if imp)
    return {"unread": total, "important": important}


async def mark(session: AsyncSession, user_id, ids: list | None, read: bool):
    stmt = update(Notification).where(Notification.user_id == user_id)
    if ids is not None:
        stmt = stmt.where(Notification.id.in_(ids))
    await session.execute(stmt.values(read_at=utcnow() if read else None))
