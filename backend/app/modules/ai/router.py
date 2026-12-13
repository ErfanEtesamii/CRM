"""Module 12.6 API. Every endpoint is read-only for business data (see service)."""
import uuid
from datetime import timedelta

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.base import utcnow
from app.core.deps import db, require
from app.modules.ai import service as svc
from app.modules.ai.models import AiLog
from app.modules.common import bad
from app.modules.identity.service import Conflict

router = APIRouter(prefix="/ai", tags=["ai"])
USE = require("ai.use")
SETTINGS = require("settings.manage")


class Ref(BaseModel):
    item_id: uuid.UUID | None = None
    person_id: uuid.UUID | None = None


@router.get("/status")
async def status(user=Depends(USE), session: AsyncSession = Depends(db)):
    cfg = await svc.get_config(session)
    return {"enabled": cfg["enabled"] and str(user.id) not in [str(u) for u in cfg["disabled_user_ids"]]}


@router.post("/summarize")
async def summarize(body: Ref, user=Depends(USE), session: AsyncSession = Depends(db)):
    try:
        out = await svc.summarize(session, user, item_id=body.item_id, person_id=body.person_id)
    except Conflict as e:
        await session.commit()
        raise bad(e)
    await session.commit()
    return out


@router.post("/next-action")
async def next_action(body: Ref, user=Depends(USE), session: AsyncSession = Depends(db)):
    try:
        out = await svc.next_action(session, user, item_id=body.item_id, person_id=body.person_id)
    except Conflict as e:
        await session.commit()
        raise bad(e)
    await session.commit()
    return out


class DraftIn(Ref):
    kind: str = "sms"
    instruction: str = Field(default="", max_length=300)


@router.post("/draft")
async def draft(body: DraftIn, user=Depends(USE), session: AsyncSession = Depends(db)):
    try:
        out = await svc.draft(session, user, kind=body.kind, item_id=body.item_id, person_id=body.person_id, instruction=body.instruction)
    except Conflict as e:
        await session.commit()
        raise bad(e)
    await session.commit()
    return out


class AskIn(BaseModel):
    question: str = Field(min_length=3, max_length=500)


@router.post("/ask")
async def ask(body: AskIn, user=Depends(USE), session: AsyncSession = Depends(db)):
    try:
        out = await svc.ask(session, user, body.question)
    except Conflict as e:
        await session.commit()
        raise bad(e)
    await session.commit()
    return out


class NamesIn(BaseModel):
    names: list[str] = Field(max_length=50)


@router.post("/clean-names")
async def clean_names(body: NamesIn, user=Depends(USE), session: AsyncSession = Depends(db)):
    out = await svc.clean_names(session, user, body.names)
    await session.commit()
    return {"items": out}


class ConfigIn(BaseModel):
    enabled: bool | None = None
    provider: str | None = None
    base_url: str | None = None
    model: str | None = None
    api_key: str | None = None
    disabled_user_ids: list[uuid.UUID] | None = None
    cost_per_1k_in: float | None = Field(default=None, ge=0)
    cost_per_1k_out: float | None = Field(default=None, ge=0)


@router.get("/config")
async def get_config(user=Depends(SETTINGS), session: AsyncSession = Depends(db)):
    return svc.public_config(await svc.get_config(session))


@router.put("/config")
async def put_config(body: ConfigIn, user=Depends(SETTINGS), session: AsyncSession = Depends(db)):
    try:
        out = await svc.save_config(session, body.model_dump(exclude_none=True))
    except Conflict as e:
        raise bad(e)
    await session.commit()
    return out


@router.get("/usage")
async def usage(days: int = 30, user=Depends(SETTINGS), session: AsyncSession = Depends(db)):
    since = utcnow() - timedelta(days=min(days, 365))
    rows = (await session.execute(select(AiLog.user_id, AiLog.feature, func.count(), func.sum(AiLog.tokens_in), func.sum(AiLog.tokens_out), func.sum(AiLog.cost))
                                  .where(AiLog.at >= since).group_by(AiLog.user_id, AiLog.feature))).all()
    return [{"user_id": u, "feature": f, "calls": n, "tokens_in": int(a or 0), "tokens_out": int(b or 0), "cost": float(c or 0)} for u, f, n, a, b, c in rows]
