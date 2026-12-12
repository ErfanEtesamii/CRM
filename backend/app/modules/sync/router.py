"""Sync + migration API (SPEC 10.4, 10.6). Admin only: `settings.manage`."""
import secrets
import uuid

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.base import utcnow
from app.core.deps import db, require
from app.modules.didar_compat.router import hash_token
from app.modules.sync import service as svc
from app.modules.sync.models import CompatLog, CompatToken, ORDER_STATUSES, SyncOrder, SyncSource

router = APIRouter(tags=["sync"])
M = require("settings.manage")


def nf(msg="یافت نشد"):
    return HTTPException(404, detail={"code": "not_found", "message": msg})


async def _src(session, sid) -> SyncSource:
    s = await session.get(SyncSource, sid)
    if s is None:
        raise nf("منبع پیدا نشد")
    return s


def _out(s: SyncSource) -> dict:
    return {"id": str(s.id), "key": s.key, "name": s.name, "active": s.active, "config": svc.mask(svc.get_config(s)),
            "poll_interval_sec": s.poll_interval_sec, "pipeline_id": str(s.pipeline_id) if s.pipeline_id else None,
            "stage_id": str(s.stage_id) if s.stage_id else None, "default_owner_rule": s.default_owner_rule, "warehouse": s.warehouse,
            "ship_from_city": s.ship_from_city, "commission_percent": float(s.commission_percent) if s.commission_percent is not None else None,
            "timezone_mode": s.timezone_mode, "last_success_at": s.last_success_at, "last_error": s.last_error}


@router.get("/sync/dashboard")
async def dashboard(user=Depends(M), session: AsyncSession = Depends(db)):
    out = await svc.dashboard(session)
    await session.commit()
    return out


@router.get("/sync/sources")
async def sources(user=Depends(M), session: AsyncSession = Depends(db)):
    out = [_out(s) for s in await svc.ensure_sources(session)]
    await session.commit()
    return out


class SourceIn(BaseModel):
    active: bool | None = None
    config: dict | None = None
    poll_interval_sec: int | None = Field(default=None, ge=30, le=86400)
    pipeline_id: uuid.UUID | None = None
    stage_id: uuid.UUID | None = None
    default_owner_rule: dict | None = None
    warehouse: str | None = None
    ship_from_city: str | None = None
    commission_percent: float | None = Field(default=None, ge=0, le=100)
    timezone_mode: str | None = None


@router.put("/sync/sources/{sid}")
async def update_source(sid: uuid.UUID, body: SourceIn, user=Depends(M), session: AsyncSession = Depends(db)):
    s = await _src(session, sid)
    data = body.model_dump(exclude_unset=True)
    if "timezone_mode" in data and data["timezone_mode"] not in ("utc", "naive_tehran"):
        raise HTTPException(422, detail={"code": "invalid", "message": "حالت زمان نامعتبر است"})
    cfg = data.pop("config", None)
    if cfg is not None:
        svc.set_config(s, cfg)
    for k, v in data.items():
        setattr(s, k, v)
    if s.active and not (s.pipeline_id and s.stage_id):
        raise HTTPException(422, detail={"code": "invalid", "message": "برای فعال‌سازی قیف و مرحله را انتخاب کنید"})
    await session.commit()
    return _out(s)


@router.post("/sync/sources/{sid}/run")
async def run_now(sid: uuid.UUID, user=Depends(M), session: AsyncSession = Depends(db)):
    s = await _src(session, sid)
    res = await svc.poll(session, s)
    await session.commit()
    return res


@router.post("/sync/sources/{sid}/toggle")
async def toggle(sid: uuid.UUID, user=Depends(M), session: AsyncSession = Depends(db)):
    s = await _src(session, sid)
    if not s.active and not (s.pipeline_id and s.stage_id):
        raise HTTPException(422, detail={"code": "invalid", "message": "ابتدا قیف و مرحله را تنظیم کنید"})
    s.active = not s.active
    await session.commit()
    return {"active": s.active}


def _order_out(o: SyncOrder, raw=False) -> dict:
    d = {"id": str(o.id), "source_id": str(o.source_id), "external_ref": o.external_ref, "status": o.status,
         "status_label": ORDER_STATUSES[o.status], "error": o.error, "attempts": o.attempts, "first_seen_at": o.first_seen_at,
         "item_id": str(o.item_id) if o.item_id else None}
    if raw:
        d["raw"] = o.raw
    return d


@router.get("/sync/orders")
async def orders(status: str | None = None, source_id: uuid.UUID | None = None, page: int = 1, user=Depends(M), session: AsyncSession = Depends(db)):
    q = select(SyncOrder)
    if status:
        q = q.where(SyncOrder.status == status)
    if source_id:
        q = q.where(SyncOrder.source_id == source_id)
    rows = (await session.execute(q.order_by(SyncOrder.first_seen_at.desc()).limit(50).offset((page - 1) * 50))).scalars().all()
    return [_order_out(o) for o in rows]


async def _order(session, oid) -> SyncOrder:
    o = await session.get(SyncOrder, oid)
    if o is None:
        raise nf("سفارش پیدا نشد")
    return o


@router.get("/sync/orders/{oid}")
async def order_detail(oid: uuid.UUID, user=Depends(M), session: AsyncSession = Depends(db)):
    return _order_out(await _order(session, oid), raw=True)


@router.post("/sync/orders/{oid}/retry")
async def retry(oid: uuid.UUID, user=Depends(M), session: AsyncSession = Depends(db)):
    o = await _order(session, oid)
    ok = await svc.retry_order(session, o)
    await session.commit()
    return _order_out(o) | {"synced": ok}


@router.post("/sync/orders/{oid}/{state}")
async def set_state(oid: uuid.UUID, state: str, user=Depends(M), session: AsyncSession = Depends(db)):
    if state not in ("manual", "ignored"):
        raise nf()
    o = await _order(session, oid)
    await svc.set_order_state(session, o, state)
    await session.commit()
    return _order_out(o)


@router.get("/sync/mapping")
async def mapping_queue(user=Depends(M), session: AsyncSession = Depends(db)):
    return await svc.unmapped_queue(session)


class MapIn(BaseModel):
    source_id: uuid.UUID
    external_key: str = Field(min_length=1, max_length=160)
    product_id: uuid.UUID
    title: str | None = None


@router.post("/sync/mapping")
async def map_it(body: MapIn, user=Depends(M), session: AsyncSession = Depends(db)):
    s = await _src(session, body.source_id)
    n = await svc.map_product(session, s, body.external_key, body.product_id, body.title)
    await session.commit()
    return {"retried_synced": n}


# ---------------------------------------------------------------- compat tokens and log

class TokenIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)


@router.post("/sync/compat-tokens", status_code=201)
async def create_token(body: TokenIn, user=Depends(M), session: AsyncSession = Depends(db)):
    raw = secrets.token_urlsafe(32)
    session.add(CompatToken(name=body.name, token_hash=hash_token(raw)))
    await session.commit()
    return {"token": raw, "note": "این کلید فقط یک بار نمایش داده می‌شود"}


@router.get("/sync/compat-tokens")
async def list_tokens(user=Depends(M), session: AsyncSession = Depends(db)):
    return [{"id": str(t.id), "name": t.name, "active": t.active, "last_used_at": t.last_used_at}
            for t in (await session.execute(select(CompatToken).order_by(CompatToken.created_at))).scalars()]


@router.delete("/sync/compat-tokens/{tid}", status_code=204)
async def revoke_token(tid: uuid.UUID, user=Depends(M), session: AsyncSession = Depends(db)):
    t = await session.get(CompatToken, tid)
    if t is None:
        raise nf()
    t.active = False
    await session.commit()


@router.get("/sync/compat-log")
async def compat_log(user=Depends(M), session: AsyncSession = Depends(db)):
    rows = (await session.execute(select(CompatLog).order_by(CompatLog.at.desc()).limit(100))).scalars().all()
    return [{"at": r.at, "path": r.path, "status": r.status, "request": r.request} for r in rows]


# ---------------------------------------------------------------- migration

@router.post("/migration/didar/import/{entity}")
async def migration_import(entity: str, file: UploadFile = File(...), user=Depends(M), session: AsyncSession = Depends(db)):
    from app.modules.identity.models import User
    from app.modules.migration import service as mig
    from app.shared.io import read_table
    if entity not in ("companies", "people", "products", "deals", "cases", "activities"):
        raise nf("نوع نامعتبر است")
    table = read_table(await file.read(), file.filename or "x.xlsx")
    if len(table) < 2:
        raise HTTPException(422, detail={"code": "empty", "message": "فایل خالی است"})
    head = [str(h).strip() for h in table[0]]
    rows = [dict(zip(head, r)) for r in table[1:]]
    um = {u.full_name: u.id for u in (await session.execute(select(User))).scalars()}
    res = await mig.import_rows(session, entity, rows, user_map=um)
    await session.commit()
    return res


@router.post("/migration/didar/recover-refs")
async def recover_refs(user=Depends(M), session: AsyncSession = Depends(db)):
    from app.modules.migration import service as mig
    n = await mig.recover_external_refs(session)
    await session.commit()
    return {"recovered": n}


@router.get("/migration/didar/report")
async def report(user=Depends(M), session: AsyncSession = Depends(db)):
    from app.modules.migration import service as mig
    return await mig.verification_report(session)
