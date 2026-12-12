"""Bots API: link codes, channels, status, and the public webhook (Telegram/Bale)."""
import hmac
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.context import Actor, current_tenant_id, set_actor, set_tenant
from app.core.config import get_settings
from app.core.deps import current_user, db, require
from app.modules.bots import service as svc
from app.modules.bots.models import TOPICS, TRANSPORTS, BotChannel

router = APIRouter(tags=["bots"])
public = APIRouter(tags=["bots-public"])


class CodeIn(BaseModel):
    transport: str


@router.get("/bots/status")
async def status(user=Depends(current_user)):
    return {"transports": {t: {"label": l, "configured": svc.configured(t), "linked": bool(svc.chat_of(user, t))}
                           for t, l in TRANSPORTS.items()}, "topics": TOPICS}


@router.post("/bots/link-code")
async def link_code(body: CodeIn, user=Depends(current_user), session: AsyncSession = Depends(db)):
    out = await svc.create_link_code(session, user, body.transport)
    await session.commit()
    return out


@router.delete("/bots/link/{transport}", status_code=204)
async def unlink(transport: str, user=Depends(current_user), session: AsyncSession = Depends(db)):
    if transport not in TRANSPORTS:
        raise HTTPException(404, detail={"code": "not_found", "message": "پیام‌رسان پیدا نشد"})
    await svc.unlink(session, user, transport)
    await session.commit()


class ChannelIn(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    transport: str
    chat_id: str = Field(min_length=1, max_length=60)
    topics: list[str] = []
    active: bool = True


def _chk(b: ChannelIn):
    if b.transport not in TRANSPORTS or any(t not in TOPICS for t in b.topics):
        raise HTTPException(422, detail={"code": "invalid", "message": "پیام‌رسان یا موضوع نامعتبر است"})


def _out(c: BotChannel) -> dict:
    return {"id": str(c.id), "name": c.name, "transport": c.transport, "chat_id": c.chat_id, "topics": c.topics,
            "active": c.active}


@router.get("/bots/channels")
async def channels(user=Depends(require("settings.manage")), session: AsyncSession = Depends(db)):
    rows = (await session.execute(select(BotChannel).where(BotChannel.tenant_id == current_tenant_id())
                                  .order_by(BotChannel.created_at))).scalars().all()
    return [_out(c) for c in rows]


@router.post("/bots/channels", status_code=201)
async def add_channel(body: ChannelIn, user=Depends(require("settings.manage")), session: AsyncSession = Depends(db)):
    _chk(body)
    c = BotChannel(**body.model_dump())
    session.add(c)
    await session.flush()
    out = _out(c)
    await session.commit()
    return out


@router.put("/bots/channels/{cid}")
async def edit_channel(cid: uuid.UUID, body: ChannelIn, user=Depends(require("settings.manage")),
                       session: AsyncSession = Depends(db)):
    _chk(body)
    c = await session.get(BotChannel, cid)
    if c is None or c.tenant_id != current_tenant_id():
        raise HTTPException(404, detail={"code": "not_found", "message": "کانال پیدا نشد"})
    for k, v in body.model_dump().items():
        setattr(c, k, v)
    await session.commit()
    return _out(c)


@router.delete("/bots/channels/{cid}", status_code=204)
async def del_channel(cid: uuid.UUID, user=Depends(require("settings.manage")), session: AsyncSession = Depends(db)):
    c = await session.get(BotChannel, cid)
    if c is not None and c.tenant_id == current_tenant_id():
        await session.delete(c)
        await session.commit()


@router.post("/bots/channels/{cid}/test")
async def test_channel(cid: uuid.UUID, user=Depends(require("settings.manage")), session: AsyncSession = Depends(db)):
    c = await session.get(BotChannel, cid)
    if c is None or c.tenant_id != current_tenant_id():
        raise HTTPException(404, detail={"code": "not_found", "message": "کانال پیدا نشد"})
    ok = svc.configured(c.transport) and await svc.send(c.transport, c.chat_id, "✅ پیام آزمایشی CRM فرازهنر")
    return {"ok": bool(ok)}


@public.post("/bots/{transport}/webhook/{secret}")
async def webhook(transport: str, secret: str, request: Request):
    from app.core.db import sessionmaker
    from app.modules.identity.models import Tenant
    expected = get_settings().bot_webhook_secret
    if transport not in TRANSPORTS or not expected or not hmac.compare_digest(expected, secret):
        raise HTTPException(404, detail={"code": "not_found", "message": "یافت نشد"})
    async with sessionmaker()() as session:
        tid = (await session.execute(select(Tenant.id).order_by(Tenant.name).limit(1))).scalar_one_or_none()
        if tid is None:
            return {"ok": True}
        set_tenant(tid)
        set_actor(Actor(type="system", name="ربات"))
        try:
            update = await request.json()
        except ValueError:
            raise HTTPException(422, detail={"code": "bad_json", "message": "بدنه نامعتبر است"})
        await svc.handle_update(session, transport, update)
        await session.commit()
    return {"ok": True}
