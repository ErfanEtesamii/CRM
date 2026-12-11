"""Module 2 API: filter registry, saved views, custom fields, search, jalali, notifications."""
from datetime import date
import asyncio
import json
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import sessionmaker
from app.core.deps import current_user, db, require
from app.shared import custom_fields as cf, filter_engine as fe, jalali, notifications as nt
from app.shared.models import CustomFieldDef, Holiday, SavedFilter
from app.shared.search import global_search

router = APIRouter()


# ---------- filters ----------

@router.get("/filters/{entity}/fields", tags=["filters"])
async def filter_fields(entity: str, user=Depends(current_user), session: AsyncSession = Depends(db)):
    if entity not in fe.REGISTRY:
        raise HTTPException(404, "موجودیت ناشناخته")
    await fe.sync_entity(session, entity)
    return {"fields": fe.registry_for_ui(entity), "comparator_labels": fe.CMP_LABELS}


class DescribeIn(BaseModel):
    filter: dict


@router.post("/filters/{entity}/describe", tags=["filters"])
async def describe(entity: str, body: DescribeIn, user=Depends(current_user), session: AsyncSession = Depends(db)):
    await fe.sync_entity(session, entity)
    fe.compile_filter(body.filter, entity)   # validates
    return {"chips": fe.describe(body.filter, entity)}


class SavedFilterIn(BaseModel):
    entity: str
    name: str
    filter: dict = {}
    columns: list = []
    sort: list = []
    shared: bool = False


@router.get("/saved-filters/{entity}", tags=["filters"])
async def list_saved(entity: str, user=Depends(current_user), session: AsyncSession = Depends(db)):
    rows = (await session.execute(select(SavedFilter).where(
        SavedFilter.entity == entity, SavedFilter.tenant_id == user.tenant_id,
        or_(SavedFilter.owner_id == user.id, SavedFilter.shared.is_(True))))).scalars().all()
    return [{"id": r.id, "name": r.name, "filter": r.filter, "columns": r.columns, "sort": r.sort,
             "shared": r.shared, "mine": r.owner_id == user.id} for r in rows]


@router.post("/saved-filters", tags=["filters"])
async def create_saved(body: SavedFilterIn, user=Depends(current_user), session: AsyncSession = Depends(db)):
    await fe.sync_entity(session, body.entity)
    fe.compile_filter(body.filter, body.entity)
    r = SavedFilter(owner_id=user.id, **body.model_dump())
    session.add(r)
    await session.commit()
    return {"id": r.id}


@router.delete("/saved-filters/{fid}", tags=["filters"])
async def delete_saved(fid: uuid.UUID, user=Depends(current_user), session: AsyncSession = Depends(db)):
    r = await session.get(SavedFilter, fid)
    if r is None or r.owner_id != user.id:
        raise HTTPException(404, "پیدا نشد")
    await session.delete(r)
    await session.commit()
    return {"ok": True}


# ---------- custom fields ----------

class CustomFieldIn(BaseModel):
    label: str
    type: str
    key: str | None = None
    options: list = []
    required: bool = False
    show_in_list: bool = False
    show_in_create_form: bool = True
    pipeline_ids: list[uuid.UUID] = []


def _cf_out(d: CustomFieldDef):
    return {"id": d.id, "entity": d.entity, "key": d.key, "label": d.label, "type": d.type,
            "type_label": cf.TYPE_LABELS[d.type], "options": d.options, "required": d.required,
            "show_in_list": d.show_in_list, "show_in_create_form": d.show_in_create_form, "order": d.order,
            "pipeline_ids": d.pipeline_ids, "deleted_at": d.deleted_at}


@router.get("/custom-fields/{entity}", tags=["custom fields"])
async def list_cf(entity: str, deleted: bool = False, user=Depends(current_user), session: AsyncSession = Depends(db)):
    defs = await cf.defs_for(session, entity, include_deleted=True)
    return [_cf_out(d) for d in defs if (d.deleted_at is not None) == deleted]


@router.post("/custom-fields/{entity}", tags=["custom fields"])
async def create_cf(entity: str, body: CustomFieldIn, user=Depends(require("settings.manage")),
                    session: AsyncSession = Depends(db)):
    d = await cf.create_def(session, entity, body.label, body.type,
                            **body.model_dump(exclude={"label", "type"}))
    await session.commit()
    return _cf_out(d)


class ReorderIn(BaseModel):
    ids: list[uuid.UUID]


@router.post("/custom-fields/{entity}/reorder", tags=["custom fields"])
async def reorder_cf(entity: str, body: ReorderIn, user=Depends(require("settings.manage")),
                     session: AsyncSession = Depends(db)):
    await cf.reorder(session, entity, body.ids)
    await session.commit()
    return {"ok": True}


@router.delete("/custom-fields/{entity}/{fid}", tags=["custom fields"])
async def delete_cf(entity: str, fid: uuid.UUID, user=Depends(require("settings.manage")),
                    session: AsyncSession = Depends(db)):
    d = await session.get(CustomFieldDef, fid)
    await cf.soft_delete(session, d)
    await session.commit()
    return {"ok": True}


@router.post("/custom-fields/{entity}/{fid}/restore", tags=["custom fields"])
async def restore_cf(entity: str, fid: uuid.UUID, user=Depends(require("settings.manage")),
                     session: AsyncSession = Depends(db)):
    d = await session.get(CustomFieldDef, fid)
    await cf.restore(session, d)
    await session.commit()
    return {"ok": True}


# ---------- search ----------

@router.get("/search", tags=["search"])
async def search(q: str, user=Depends(current_user)):
    res = await global_search(sessionmaker(), user, q)
    return {t: [h.__dict__ for h in hits] for t, hits in res.items()}


# ---------- jalali / holidays ----------

@router.get("/calendar/holidays", tags=["calendar"])
async def holidays(user=Depends(current_user), session: AsyncSession = Depends(db)):
    rows = (await session.execute(select(Holiday).where(Holiday.tenant_id == user.tenant_id).order_by(Holiday.day))
            ).scalars().all()
    return [{"id": h.id, "day": h.day, "jalali": jalali.format_jalali_date(h.day, False), "title": h.title}
            for h in rows]


class HolidayIn(BaseModel):
    day: date
    title: str


@router.post("/calendar/holidays", tags=["calendar"])
async def add_holiday(body: HolidayIn, user=Depends(require("settings.manage")), session: AsyncSession = Depends(db)):
    session.add(Holiday(day=body.day, title=body.title))
    await session.commit()
    return {"ok": True}


@router.delete("/calendar/holidays/{hid}", tags=["calendar"])
async def del_holiday(hid: uuid.UUID, user=Depends(require("settings.manage")), session: AsyncSession = Depends(db)):
    h = await session.get(Holiday, hid)
    await session.delete(h)
    await session.commit()
    return {"ok": True}


# ---------- notifications ----------

def _n_out(n):
    return {"id": n.id, "category": n.category, "category_label": nt.CATEGORIES[n.category], "title": n.title,
            "body": n.body, "link": n.link, "important": n.important, "read": n.read_at is not None,
            "created_at": n.created_at}


@router.get("/notifications", tags=["notifications"])
async def list_notifications(tab: str = "all", user=Depends(current_user), session: AsyncSession = Depends(db)):
    rows = await nt.list_for(session, user.id, tab)
    return {"items": [_n_out(n) for n in rows], "counts": await nt.unread_count(session, user.id)}


class MarkIn(BaseModel):
    ids: list[uuid.UUID] | None = None   # None = all
    read: bool = True


@router.post("/notifications/mark", tags=["notifications"])
async def mark(body: MarkIn, user=Depends(current_user), session: AsyncSession = Depends(db)):
    await nt.mark(session, user.id, body.ids, body.read)
    await session.commit()
    return await nt.unread_count(session, user.id)


@router.get("/notifications/stream", tags=["notifications"])
async def stream(request: Request, user=Depends(current_user)):
    """Server-sent events: pushes unread counts whenever they change (checks every 5 s)."""
    uid = user.id

    async def gen():
        last = None
        while not await request.is_disconnected():
            async with sessionmaker()() as s:
                c = await nt.unread_count(s, uid)
            if c != last:
                last = c
                yield f"data: {json.dumps(c)}\n\n"
            await asyncio.sleep(5)

    return StreamingResponse(gen(), media_type="text/event-stream")
