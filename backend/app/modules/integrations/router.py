"""Module 12.7 management API (staff, `api.manage`): tokens, webhooks, delivery log + replay, sandbox, event/scope catalog."""
import uuid

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.base import utcnow
from app.core.deps import db, require
from app.modules.common import bad, nf
from app.modules.identity.service import Conflict
from app.modules.integrations import sandbox as sbx, service as svc
from app.modules.integrations.models import ApiToken, WebhookDelivery, WebhookSubscription

router = APIRouter(prefix="/integrations", tags=["integrations"])
MANAGE = require("api.manage")


@router.get("/catalog")
async def catalog(user=Depends(MANAGE)):
    return {"scopes": svc.SCOPES, "resources": svc.RESOURCES, "events": svc.WEBHOOK_EVENTS}


def _tok(t: ApiToken) -> dict:
    return {"id": t.id, "name": t.name, "prefix": t.prefix, "scopes": t.scopes, "user_id": t.user_id, "rate_limit_per_min": t.rate_limit_per_min, "active": t.active,
            "sandbox": t.sandbox, "expires_at": t.expires_at, "last_used_at": t.last_used_at, "created_at": t.created_at}


@router.get("/tokens")
async def tokens(user=Depends(MANAGE), session: AsyncSession = Depends(db)):
    return [_tok(t) for t in (await session.execute(select(ApiToken).order_by(ApiToken.created_at.desc()))).scalars()]


class TokenIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    scopes: list[str]
    user_id: uuid.UUID | None = None
    rate_limit_per_min: int = Field(default=120, ge=1, le=6000)
    expires_days: int | None = Field(default=None, ge=1, le=3650)


@router.post("/tokens", status_code=201)
async def create_token(body: TokenIn, user=Depends(MANAGE), session: AsyncSession = Depends(db)):
    try:
        t, raw = await svc.create_token(session, name=body.name, scopes=body.scopes, user_id=body.user_id or user.id, rate_limit=body.rate_limit_per_min,
                                        expires_days=body.expires_days, created_by=user.id)
    except Conflict as e:
        raise bad(e)
    await session.commit()
    return {**_tok(t), "token": raw, "note": "این توکن فقط همین یک بار نمایش داده می‌شود."}


@router.post("/tokens/{tid}/revoke")
async def revoke(tid: uuid.UUID, user=Depends(MANAGE), session: AsyncSession = Depends(db)):
    t = await session.get(ApiToken, tid)
    if t is None:
        raise nf("توکن پیدا نشد")
    t.active = False
    await session.commit()
    return _tok(t)


@router.post("/sandbox/token", status_code=201)
async def sandbox_token(user=Depends(MANAGE), session: AsyncSession = Depends(db)):
    t, raw = await sbx.create_sandbox_token(session, user.id)
    await session.commit()
    return {**_tok(t), "token": raw, "note": "این توکن فقط به داده‌ی آزمایشی سندباکس دسترسی دارد و فقط یک بار نمایش داده می‌شود."}


def _sub(s: WebhookSubscription) -> dict:
    return {"id": s.id, "name": s.name, "url": s.url, "events": s.events, "active": s.active, "consecutive_failures": s.consecutive_failures, "disabled_reason": s.disabled_reason,
            "created_at": s.created_at}


@router.get("/webhooks")
async def webhooks(user=Depends(MANAGE), session: AsyncSession = Depends(db)):
    return [_sub(s) for s in (await session.execute(select(WebhookSubscription).order_by(WebhookSubscription.created_at.desc()))).scalars()]


class HookIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    url: str
    events: list[str]


@router.post("/webhooks", status_code=201)
async def create_webhook(body: HookIn, user=Depends(MANAGE), session: AsyncSession = Depends(db)):
    try:
        s, secret = await svc.create_subscription(session, name=body.name, url=body.url, events=body.events, created_by=user.id)
    except Conflict as e:
        raise bad(e)
    await session.commit()
    return {**_sub(s), "secret": secret, "note": "کلید امضا فقط همین یک بار نمایش داده می‌شود."}


class HookPatch(BaseModel):
    name: str | None = None
    events: list[str] | None = None
    active: bool | None = None


@router.patch("/webhooks/{wid}")
async def patch_webhook(wid: uuid.UUID, body: HookPatch, user=Depends(MANAGE), session: AsyncSession = Depends(db)):
    s = await session.get(WebhookSubscription, wid)
    if s is None:
        raise nf("وبهوک پیدا نشد")
    try:
        if body.events is not None:
            s.events = svc.check_events(body.events)
    except Conflict as e:
        raise bad(e)
    if body.name:
        s.name = body.name
    if body.active is not None:
        s.active = body.active
        if body.active:
            s.consecutive_failures, s.disabled_reason = 0, None
    await session.commit()
    return _sub(s)


@router.delete("/webhooks/{wid}", status_code=204)
async def delete_webhook(wid: uuid.UUID, user=Depends(MANAGE), session: AsyncSession = Depends(db)):
    s = await session.get(WebhookSubscription, wid)
    if s is None:
        raise nf("وبهوک پیدا نشد")
    await session.delete(s)
    await session.commit()


@router.get("/webhooks/{wid}/deliveries")
async def deliveries(wid: uuid.UUID, status: str | None = None, limit: int = 50, user=Depends(MANAGE), session: AsyncSession = Depends(db)):
    stmt = select(WebhookDelivery).where(WebhookDelivery.subscription_id == wid)
    if status:
        stmt = stmt.where(WebhookDelivery.status == status)
    rows = (await session.execute(stmt.order_by(WebhookDelivery.created_at.desc()).limit(min(limit, 200)))).scalars().all()
    return [{"id": d.id, "event_id": d.event_id, "type": d.event_type, "status": d.status, "attempts": d.attempts, "http_status": d.last_status_code, "error": d.last_error,
             "created_at": d.created_at, "delivered_at": d.delivered_at, "next_attempt_at": d.next_attempt_at} for d in rows]


@router.post("/deliveries/{did}/replay")
async def replay(did: uuid.UUID, user=Depends(MANAGE), session: AsyncSession = Depends(db)):
    d = await session.get(WebhookDelivery, did)
    if d is None:
        raise nf("ارسال پیدا نشد")
    sub = await session.get(WebhookSubscription, d.subscription_id)
    if sub is None or not sub.active:
        raise bad(Conflict("وبهوک غیرفعال است؛ اول آن را فعال کنید"))
    d.status, d.attempts, d.first_attempt_at, d.next_attempt_at, d.last_error = "pending", 0, None, utcnow(), None
    await session.commit()
    return {"ok": True}


@router.post("/webhooks/{wid}/test")
async def test_ping(wid: uuid.UUID, user=Depends(MANAGE), session: AsyncSession = Depends(db)):
    s = await session.get(WebhookSubscription, wid)
    if s is None:
        raise nf("وبهوک پیدا نشد")
    d = WebhookDelivery(subscription_id=s.id, event_id=uuid.uuid4(), event_type="webhook.test", occurred_at=utcnow(), data={"message": "ping"}, status="pending", next_attempt_at=utcnow())
    session.add(d)
    await session.flush()
    status = await svc.deliver(session, d)
    await session.commit()
    return {"status": status, "http_status": d.last_status_code, "error": d.last_error}
