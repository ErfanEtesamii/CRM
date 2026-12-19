"""Module 4 API: pipelines and stages (editor), lookups, kanban board, list with summary,
forecast, item detail, stage moves, won / lost / close / reopen, lines, involved people,
links, pins, bulk actions and the item timeline."""
from datetime import date, datetime, timedelta
import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import and_, delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import sentence, write_audit
from app.core.base import utcnow
from app.core.deps import current_user, db, require
from app.core.visibility import can, visible, with_visibility_flag
from app.modules.identity.models import AuditLog, User
from app.modules.identity.service import Conflict
from app.modules.people import service as people_svc
from app.modules.people.models import Company, ContactPhone, Person, PersonCompany
from app.modules.pipelines import service as svc
from app.modules.pipelines.models import (DealLine, ItemLink, ItemPerson, LostReason, PAYMENT_STATUSES, Pin,
                                          Pipeline, PipelineItem, PRIORITIES, Source, Stage, StageHistory,
                                          STATUSES, Tag)
from app.shared import filter_engine as fe
from app.shared import jalali
from app.shared.custom_fields import defs_for, register_defs, validate_custom
from app.shared.search import normalize_fa

router = APIRouter(tags=["pipelines"])
I = PipelineItem
PAGE = 20
ROUTE = {"deal": "deals", "case": "cases"}


async def _sync_custom(session, kind):
    register_defs(kind, await defs_for(session, kind), PipelineItem, "معامله:" if kind == "deal" else "کارت:")


fe.SYNC_HOOKS["deal"] = lambda s: _sync_custom(s, "deal")
fe.SYNC_HOOKS["case"] = lambda s: _sync_custom(s, "case")


def _err(e: Exception):
    if isinstance(e, svc.Forbidden):
        return HTTPException(403, detail={"code": "forbidden", "message": str(e), "permission": e.permission})
    if isinstance(e, svc.StaleVersion):
        return HTTPException(409, detail={"code": "stale", "message": str(e)})
    if isinstance(e, svc.NeedsConfirmation):
        return HTTPException(409, detail={"code": "planned_activities", "message": str(e), "planned": e.planned})
    if isinstance(e, Conflict):
        return HTTPException(409, detail={"code": "conflict", "message": str(e)})
    raise e


def _404(what="مورد"):
    return HTTPException(404, detail={"code": "not_found", "message": f"{what} پیدا نشد یا اجازه دیدنش را ندارید"})


def _kind(kind: str) -> str:
    if kind not in ("deal", "case"):
        raise HTTPException(400, detail={"code": "bad_kind", "message": "نوع نامعتبر"})
    return kind


async def _item(session, user, iid) -> PipelineItem:
    it = await session.get(I, iid)
    if it is None or it.deleted_at is not None or it.tenant_id != svc.current_tenant_id():
        raise _404()
    ok = (await session.execute(visible(select(I.id).where(I.id == iid), user, it.kind, I))).first()
    if not ok:
        raise _404("معامله" if it.kind == "deal" else "کارت")
    return it


# ====================== pipelines and stages ======================

def _stage_out(s: Stage):
    return {"id": str(s.id), "name": s.name, "emoji": s.emoji, "description": s.description, "order": s.order,
            "default_probability": s.default_probability, "stagnant_days": s.stagnant_days,
            "rotten_days": s.rotten_days, "is_final": s.is_final,
            "cadence_template_id": str(s.cadence_template_id) if s.cadence_template_id else None}


async def _pipeline_out(session, p: Pipeline):
    return {"id": str(p.id), "kind": p.kind, "name": p.name, "order": p.order, "use_probability": p.use_probability,
            "global_rotten_days": p.global_rotten_days, "archived": p.archived,
            "stages": [_stage_out(s) for s in await svc.stages(session, p.id)]}


@router.get("/pipelines")
async def list_pipelines(kind: str, include_archived: bool = False, user=Depends(current_user),
                         session: AsyncSession = Depends(db)):
    q = select(Pipeline).where(Pipeline.tenant_id == svc.current_tenant_id(), Pipeline.kind == _kind(kind))
    if not include_archived:
        q = q.where(Pipeline.archived.is_(False))
    out = [await _pipeline_out(session, p) for p in (await session.execute(q.order_by(Pipeline.order))).scalars()]
    last = ((user.settings or {}).get("last_pipeline") or {}).get(kind)
    if not any(p["id"] == last for p in out):
        last = out[0]["id"] if out else None
    return {"items": out, "last_used": last, "can_edit": can(user, "settings.manage")}


@router.post("/pipelines/{pid}/use")
async def remember_pipeline(pid: uuid.UUID, user=Depends(current_user), session: AsyncSession = Depends(db)):
    p = await svc.pipeline_of(session, pid)
    s = dict(user.settings or {})
    s["last_pipeline"] = {**(s.get("last_pipeline") or {}), p.kind: str(p.id)}
    user.settings = s
    session.info["skip_audit"] = True
    await session.commit()
    return {"ok": True}


class StageBody(BaseModel):
    id: uuid.UUID | None = None
    name: str
    emoji: str | None = None
    description: str | None = None
    default_probability: int = Field(0, ge=0, le=100)
    stagnant_days: int | None = Field(None, ge=1)
    rotten_days: int | None = Field(None, ge=1)
    is_final: bool = False


class PipelineBody(BaseModel):
    kind: str = Field(pattern="^(deal|case)$")
    name: str
    use_probability: bool = True
    global_rotten_days: int | None = Field(None, ge=1)
    stages: list[StageBody]
    removed: dict[str, uuid.UUID | None] = {}       # deleted stage id -> target stage id


async def _save(session, user, body: PipelineBody, pid=None):
    try:
        p = await svc.save_pipeline(session, kind=body.kind, name=body.name, pipeline_id=pid,
                                    use_probability=body.use_probability, global_rotten_days=body.global_rotten_days,
                                    stages_in=[svc.StageIn(**s.model_dump()) for s in body.stages],
                                    removed=body.removed, user=user)
    except (Conflict, svc.Forbidden) as e:
        raise _err(e)
    await session.commit()
    return await _pipeline_out(session, p)


@router.post("/pipelines", status_code=201)
async def create_pipeline(body: PipelineBody, user=Depends(current_user), session: AsyncSession = Depends(db)):
    return await _save(session, user, body)


@router.put("/pipelines/{pid}")
async def update_pipeline(pid: uuid.UUID, body: PipelineBody, user=Depends(current_user),
                          session: AsyncSession = Depends(db)):
    return await _save(session, user, body, pid)


@router.get("/pipelines/{pid}/stage-counts")
async def stage_counts(pid: uuid.UUID, user=Depends(current_user), session: AsyncSession = Depends(db)):
    """For the editor's delete dialogs: how many items each stage holds (all users, all statuses)."""
    rows = (await session.execute(select(I.stage_id, func.count()).where(
        I.pipeline_id == pid, I.deleted_at.is_(None)).group_by(I.stage_id))).all()
    return {str(s): n for s, n in rows}


class PipelineDelete(BaseModel):
    target_stage_id: uuid.UUID | None = None
    archive_items: bool = False


@router.post("/pipelines/{pid}/delete")
async def delete_pipeline(pid: uuid.UUID, body: PipelineDelete, user=Depends(current_user),
                          session: AsyncSession = Depends(db)):
    try:
        p = await svc.pipeline_of(session, pid)
        moved = await svc.delete_pipeline(session, p, body.target_stage_id, body.archive_items, user=user)
    except (Conflict, svc.Forbidden) as e:
        raise _err(e)
    await session.commit()
    return {"moved": moved}


@router.post("/pipelines/reorder")
async def reorder_pipelines(ids: list[uuid.UUID], user=Depends(require("settings.manage")),
                            session: AsyncSession = Depends(db)):
    for i, pid in enumerate(ids):
        p = await svc.pipeline_of(session, pid)
        p.order = i
    await session.commit()
    return {"ok": True}


# ====================== lookups: lost reasons, sources, tags ======================

LOOKUPS = {"lost-reasons": LostReason, "sources": Source, "tags": Tag}


def _lk_out(o):
    d = {"id": str(o.id), "name": o.name}
    for k in ("color", "cost_per_month", "archived", "order", "kind"):
        if hasattr(o, k):
            d[k] = getattr(o, k)
    return d


@router.get("/lookups/{name}")
async def list_lookup(name: str, user=Depends(current_user), session: AsyncSession = Depends(db)):
    M = LOOKUPS.get(name)
    if M is None:
        raise _404("فهرست")
    q = select(M).where(M.tenant_id == svc.current_tenant_id())
    q = q.order_by(M.order if hasattr(M, "order") else M.name)
    return [_lk_out(o) for o in (await session.execute(q)).scalars()]


class LookupBody(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    color: str | None = None
    cost_per_month: int | None = Field(None, ge=0)
    archived: bool | None = None


@router.post("/lookups/{name}", status_code=201)
async def create_lookup(name: str, body: LookupBody, user=Depends(current_user), session: AsyncSession = Depends(db)):
    M = LOOKUPS.get(name)
    if M is None:
        raise _404("فهرست")
    if name != "tags" and not can(user, "settings.manage"):
        raise HTTPException(403, detail={"code": "forbidden", "message": "شما اجازه این کار را ندارید",
                                         "permission": "settings.manage"})
    if name == "tags":
        ex = (await session.execute(select(Tag).where(Tag.tenant_id == svc.current_tenant_id(),
                                                      Tag.name == body.name.strip()))).scalar_one_or_none()
        if ex:
            return _lk_out(ex)
    o = M(name=body.name.strip())
    for k in ("color", "cost_per_month"):
        if getattr(body, k) is not None and hasattr(o, k):
            setattr(o, k, getattr(body, k))
    if hasattr(o, "order"):
        o.order = ((await session.execute(select(func.max(M.order)).where(
            M.tenant_id == svc.current_tenant_id()))).scalar() or 0) + 1
    session.add(o)
    await session.commit()
    return _lk_out(o)


@router.patch("/lookups/{name}/{oid}")
async def update_lookup(name: str, oid: uuid.UUID, body: LookupBody, user=Depends(require("settings.manage")),
                        session: AsyncSession = Depends(db)):
    M = LOOKUPS.get(name)
    o = await session.get(M, oid) if M else None
    if o is None:
        raise _404()
    o.name = body.name.strip()
    for k in ("color", "cost_per_month", "archived"):
        if getattr(body, k) is not None and hasattr(o, k):
            setattr(o, k, getattr(body, k))
    await session.commit()
    return _lk_out(o)


# ====================== quick filter -> filter engine ======================

class Quick(BaseModel):
    tag_ids: list[uuid.UUID] = []
    no_tag: bool = False
    source_ids: list[uuid.UUID] = []
    created_days: int | None = Field(None, ge=1)
    created_from: date | None = None
    created_to: date | None = None
    status: list[str] = []
    no_activity: bool = False
    rotten: bool = False
    stagnant: bool = False
    owner_ids: list[str] = []          # user ids or "me"


def quick_filter(kind: str, q: Quick | None) -> dict | None:
    """The kanban quick-filter panel is a thin layer over the shared filter engine."""
    if q is None:
        return None
    k, items = kind, []
    if q.tag_ids:
        items.append({"field": f"{k}.tags", "cmp": "in", "value": [str(t) for t in q.tag_ids]})
    if q.no_tag:
        items.append({"field": f"{k}.tags", "cmp": "empty"})
    if q.source_ids:
        items.append({"field": f"{k}.source_id", "cmp": "in", "value": [str(s) for s in q.source_ids]})
    if q.created_days:
        items.append({"field": f"{k}.created_at", "cmp": "last_n_days", "value": q.created_days})
    if q.created_from and q.created_to:
        items.append({"field": f"{k}.created_at", "cmp": "between",
                      "value": [q.created_from.isoformat(), q.created_to.isoformat()]})
    if q.status:
        items.append({"field": f"{k}.status", "cmp": "in", "value": q.status})
    if q.no_activity:
        items.append({"field": f"{k}.has_next_activity", "cmp": "is", "value": False})
    if q.rotten:
        items.append({"field": f"{k}.is_rotten", "cmp": "is", "value": True})
    if q.stagnant:
        items.append({"field": f"{k}.is_stagnant", "cmp": "is", "value": True})
    if q.owner_ids:
        items.append({"field": f"{k}.owner_id", "cmp": "in", "value": q.owner_ids})
    return {"op": "and", "items": items} if items else None


def _and(*nodes):
    nodes = [n for n in nodes if n]
    if not nodes:
        return None
    return nodes[0] if len(nodes) == 1 else {"op": "and", "items": nodes}


def _today_and_past():
    """Only items with an activity due today or overdue (next_activity_at filled by Module 5)."""
    end = jalali.local_day_start_utc(jalali.tehran_today() + timedelta(days=1))
    return or_(I.has_overdue.is_(True), and_(I.next_activity_at.is_not(None), I.next_activity_at < end))


async def _base(session, user, kind, filter_node=None, q: str | None = None, pipeline_id=None,
                status=None, today_and_past=False):
    await fe.sync_entity(session, kind)
    stmt = select(I).where(I.kind == kind)
    if pipeline_id:
        stmt = stmt.where(I.pipeline_id == pipeline_id)
    else:
        stmt = stmt.where(I.pipeline_id.in_(select(Pipeline.id).where(Pipeline.archived.is_(False))))
    if status:
        stmt = stmt.where(I.status.in_(status if isinstance(status, list) else [status]))
    if q:
        qn = normalize_fa(q).lstrip("#")
        stmt = stmt.where(or_(I.search_text.contains(qn), I.person_id.in_(
            select(Person.id).where(Person.search_text.contains(qn)))))
    if today_and_past:
        stmt = stmt.where(_today_and_past())
    # visibility is applied by the caller: visible() for sums, with_visibility_flag() for rows
    return fe.apply_filter(stmt, filter_node, kind, None, fe.Ctx(user_id=user.id))


# ====================== serialisation ======================

async def _extras(session, items):
    ids = [i.id for i in items]
    pids = {i.person_id for i in items if i.person_id} | {i.referrer_person_id for i in items if i.referrer_person_id}
    cids = {i.company_id for i in items if i.company_id}
    uids = {i.owner_id for i in items if i.owner_id}
    stage_ids = {i.stage_id for i in items}
    out = {
        "people": dict((await session.execute(select(Person.id, Person.display_name).where(
            Person.id.in_(pids)))).all()) if pids else {},
        "companies": dict((await session.execute(select(Company.id, Company.name).where(
            Company.id.in_(cids)))).all()) if cids else {},
        "users": dict((await session.execute(select(User.id, User.full_name).where(User.id.in_(uids)))).all())
        if uids else {},
        "stages": {s.id: s for s in (await session.execute(select(Stage).where(Stage.id.in_(stage_ids)))).scalars()},
        "lines": dict((await session.execute(select(DealLine.item_id, func.count()).where(
            DealLine.item_id.in_(ids)).group_by(DealLine.item_id))).all()) if ids else {},
        "lines_sum": dict((await session.execute(select(DealLine.item_id, func.sum(DealLine.line_total)).where(
            DealLine.item_id.in_(ids)).group_by(DealLine.item_id))).all()) if ids else {},
        "tags": {t.id: t for t in (await session.execute(select(Tag).where(
            Tag.tenant_id == svc.current_tenant_id()))).scalars()},
        "pipelines": dict((await session.execute(select(Pipeline.id, Pipeline.name).where(
            Pipeline.tenant_id == svc.current_tenant_id()))).all()),
        "sources": dict((await session.execute(select(Source.id, Source.name).where(
            Source.tenant_id == svc.current_tenant_id()))).all()),
    }
    return out


def _amount_visible(user, it):
    return it.owner_id == user.id or can(user, "deals.see_others_amount")


def item_card(user, it: PipelineItem, ex: dict) -> dict:
    st = ex["stages"].get(it.stage_id)
    show_amount = _amount_visible(user, it)
    ls = ex["lines_sum"].get(it.id)
    return {
        "id": str(it.id), "kind": it.kind, "number": it.number, "title": it.title, "status": it.status,
        "status_label": STATUSES.get(it.status), "pipeline_id": str(it.pipeline_id),
        "pipeline": ex["pipelines"].get(it.pipeline_id), "stage_id": str(it.stage_id),
        "stage": st.name if st else None, "stage_emoji": st.emoji if st else None,
        "person_id": str(it.person_id) if it.person_id else None, "person": ex["people"].get(it.person_id),
        "company_id": str(it.company_id) if it.company_id else None, "company": ex["companies"].get(it.company_id),
        "owner_id": str(it.owner_id) if it.owner_id else None, "owner": ex["users"].get(it.owner_id),
        "amount": it.amount if (show_amount and it.kind == "deal") else None, "currency": it.currency,
        "amount_differs": bool(it.kind == "deal" and ls is not None and int(ls) != int(it.amount or 0)),
        "probability": it.probability, "expected_close_date": it.expected_close_date.isoformat()
        if it.expected_close_date else None,
        "payment_status": it.payment_status, "lines_count": ex["lines"].get(it.id, 0),
        "tags": [{"id": str(t), "name": ex["tags"][t].name, "color": ex["tags"][t].color}
                 for t in (it.tags or []) if t in ex["tags"]],
        "source": ex["sources"].get(it.source_id), "source_id": str(it.source_id) if it.source_id else None,
        "created_at": it.created_at.isoformat(), "age": jalali.days_ago(it.created_at),
        "stage_entered_at": it.stage_entered_at.isoformat() if it.stage_entered_at else None,
        "won_at": it.won_at.isoformat() if it.won_at else None, "lost_at": it.lost_at.isoformat() if it.lost_at else None,
        "closed_at": it.closed_at.isoformat() if it.closed_at else None,
        "health": {"no_next": not it.has_next_activity, "overdue": it.has_overdue, "stagnant": it.is_stagnant,
                   "rotten": it.is_rotten, "score": it.health_score},
        "next_activity_at": it.next_activity_at.isoformat() if it.next_activity_at else None,
        "priority": it.priority, "custom": it.custom or {}, "version": it.version,
        "stage_progress": None,
    }


async def _cards(session, user, rows):
    items = [r[0] for r in rows if r[1]]
    ex = await _extras(session, items)
    out = []
    for it, vis in rows:
        out.append(item_card(user, it, ex) if vis else {"id": None, "title": it.title, "masked": True})
    return out


async def _summary(session, base):
    """Count and sum for open, won, lost and total (list view bar). Amounts the user may not see are left out."""
    sub = base.subquery()
    rows = (await session.execute(select(sub.c.status, func.count(), func.coalesce(func.sum(sub.c.amount), 0))
                                  .group_by(sub.c.status))).all()
    out = {k: {"count": 0, "sum": 0} for k in ("open", "won", "lost", "closed")}
    for st, n, s in rows:
        out[st] = {"count": n, "sum": int(s)}
    out["total"] = {"count": sum(v["count"] for v in out.values()), "sum": sum(v["sum"] for v in out.values())}
    return out


def _amount_scope(stmt, user):
    if can(user, "deals.see_others_amount"):
        return stmt
    return stmt.where(I.owner_id == user.id)


# ====================== kanban ======================

class BoardIn(BaseModel):
    kind: str = Field("deal", pattern="^(deal|case)$")
    pipeline_id: uuid.UUID
    quick: Quick | None = None
    filter: dict | None = None
    today_and_past: bool = False
    q: str | None = None
    sort: str = "stage_entered"     # Didar «تغییر ترتیب نمایش»


BOARD_SORTS = {"stage_entered": lambda: (I.stage_entered_at.desc(), I.id), "created": lambda: (I.created_at.desc(), I.id),
               "amount": lambda: (I.amount.desc(), I.id), "next_activity": lambda: (I.next_activity_at.asc().nulls_last(), I.id),
               "last_activity": lambda: (I.last_activity_done_at.desc().nulls_last(), I.id), "title": lambda: (I.title.asc(), I.id),
               "close_date": lambda: (I.expected_close_date.asc().nulls_last(), I.id)}


def _board_order(sort: str):
    return BOARD_SORTS.get(sort, BOARD_SORTS["stage_entered"])()


@router.post("/items/board")
async def board(body: BoardIn, user=Depends(current_user), session: AsyncSession = Depends(db)):
    pl = await svc.pipeline_of(session, body.pipeline_id)
    node = _and(quick_filter(body.kind, body.quick), body.filter)
    base = await _base(session, user, body.kind, node, body.q, pl.id, "open", body.today_and_past)
    sub = visible(base, user, body.kind, I).subquery()
    agg = dict((s, (n, a)) for s, n, a in (await session.execute(
        select(sub.c.stage_id, func.count(), func.coalesce(func.sum(sub.c.amount), 0)).group_by(sub.c.stage_id))).all())
    sums_mine = {}
    if not can(user, "deals.see_others_amount"):
        sub2 = _amount_scope(visible(base, user, body.kind, I), user).subquery()
        sums_mine = dict((s, a) for s, a in (await session.execute(
            select(sub2.c.stage_id, func.coalesce(func.sum(sub2.c.amount), 0)).group_by(sub2.c.stage_id))).all())
    cols = []
    for st in await svc.stages(session, pl.id):
        n, a = agg.get(st.id, (0, 0))
        if sums_mine is not None and not can(user, "deals.see_others_amount"):
            a = sums_mine.get(st.id, 0)
        rows = (await session.execute(with_visibility_flag(
            base.where(I.stage_id == st.id), user, body.kind, I)
            .order_by(*_board_order(body.sort)).limit(PAGE))).all()
        cols.append({"stage": _stage_out(st), "count": n, "sum": int(a) if body.kind == "deal" else None,
                     "items": await _cards(session, user, rows)})
    return {"pipeline": await _pipeline_out(session, pl), "columns": cols, "page_size": PAGE}


class ColumnIn(BoardIn):
    stage_id: uuid.UUID
    offset: int = Field(0, ge=0)


@router.post("/items/column")
async def column(body: ColumnIn, user=Depends(current_user), session: AsyncSession = Depends(db)):
    node = _and(quick_filter(body.kind, body.quick), body.filter)
    base = await _base(session, user, body.kind, node, body.q, body.pipeline_id, "open", body.today_and_past)
    rows = (await session.execute(with_visibility_flag(base.where(I.stage_id == body.stage_id), user, body.kind, I)
                                  .order_by(*_board_order(body.sort)).offset(body.offset).limit(PAGE))).all()
    return {"items": await _cards(session, user, rows)}


# ====================== list ======================

class ListIn(BaseModel):
    kind: str = Field("deal", pattern="^(deal|case)$")
    pipeline_id: uuid.UUID | None = None
    filter: dict | None = None
    quick: Quick | None = None
    q: str | None = None
    status: list[str] = []
    sort: str = "-created_at"
    page: int = Field(1, ge=1)
    size: int = Field(25, ge=1, le=200)


SORTS = {"created_at": I.created_at, "title": I.title, "amount": I.amount, "number": I.number,
         "expected_close_date": I.expected_close_date, "stage_entered_at": I.stage_entered_at,
         "next_activity_at": I.next_activity_at, "updated_at": I.updated_at}


@router.post("/items/query")
async def query_items(body: ListIn, user=Depends(current_user), session: AsyncSession = Depends(db)):
    node = _and(quick_filter(body.kind, body.quick), body.filter)
    base = await _base(session, user, body.kind, node, body.q, body.pipeline_id)
    vbase = visible(base, user, body.kind, I)
    summary = await _summary(session, _amount_scope(vbase, user))
    if not can(user, "deals.see_others_amount"):
        counts = await _summary(session, vbase)
        for k in summary:
            summary[k]["count"] = counts[k]["count"]
    if body.status:
        base = base.where(I.status.in_(body.status))
    stmt = with_visibility_flag(base, user, body.kind, I)
    total = (await session.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
    col = SORTS.get(body.sort.lstrip("-"), I.created_at)
    stmt = stmt.order_by(col.desc().nulls_last() if body.sort.startswith("-") else col.asc().nulls_last(), I.id)
    rows = (await session.execute(stmt.offset((body.page - 1) * body.size).limit(body.size))).all()
    return {"items": await _cards(session, user, rows), "total": total, "page": body.page, "size": body.size,
            "summary": summary}


# ====================== forecast ======================

class ForecastIn(BaseModel):
    pipeline_id: uuid.UUID
    start: date | None = None
    months: int = Field(6, ge=1, le=12)
    quick: Quick | None = None
    filter: dict | None = None


@router.post("/items/forecast")
async def forecast(body: ForecastIn, user=Depends(current_user), session: AsyncSession = Depends(db)):
    pl = await svc.pipeline_of(session, body.pipeline_id)
    node = _and(quick_filter("deal", body.quick), body.filter)
    base = visible(await _base(session, user, "deal", node, None, pl.id, "open"), user, "deal", I)
    res = await svc.forecast(session, base, body.start or jalali.tehran_today(), body.months)
    sts = await svc.stages(session, pl.id)
    pos = {s.id: i for i, s in enumerate(sts)}
    all_items = [d for c in res["columns"] for d in c["items"]] + res["no_date"]["items"]
    ex = await _extras(session, all_items)

    def cards(items):
        out = []
        for d in items:
            c = item_card(user, d, ex)
            c["stage_progress"] = {"index": pos.get(d.stage_id, 0) + 1, "total": len(sts)}
            out.append(c)
        return out

    hide = not can(user, "deals.see_others_amount")

    def money(items, key):
        if not hide:
            return None
        mine = [d for d in items if d.owner_id == user.id]
        return sum(int(d.amount or 0) for d in mine) if key == "raw" else sum(
            svc.weighted(d.amount, d.probability) for d in mine)

    cols = []
    for c in res["columns"]:
        cols.append({"start": c["start"].isoformat(), "end": c["end"].isoformat(), "label": c["label"],
                     "count": c["count"], "raw": money(c["items"], "raw") if hide else c["raw"],
                     "weighted": money(c["items"], "w") if hide else c["weighted"], "items": cards(c["items"])})
    nd = res["no_date"]
    return {"columns": cols, "no_date": {"count": nd["count"],
                                          "raw": money(nd["items"], "raw") if hide else nd["raw"],
                                          "items": cards(nd["items"])},
            "use_probability": pl.use_probability}


class SetDatesIn(BaseModel):
    pipeline_id: uuid.UUID
    date: date


@router.post("/items/forecast/set-dates")
async def set_all_dates(body: SetDatesIn, user=Depends(require("deals.manage")), session: AsyncSession = Depends(db)):
    """«تعیین تاریخ برای تمام معاملات باز» — only the open deals without a date that the user can see."""
    base = visible(await _base(session, user, "deal", None, None, body.pipeline_id, "open"), user, "deal", I)
    items = (await session.execute(base.where(I.expected_close_date.is_(None)))).scalars().all()
    for it in items:
        it.expected_close_date = body.date
        svc.bump(it)
    if items:
        write_audit(session, "bulk_update", entity_type="pipeline_items", entity_label_="تاریخ احتمالی بستن",
                    meta={"bulk": True, "count": len(items), "date": body.date.isoformat()})
    await session.commit()
    return {"updated": len(items)}


# ====================== create / read / update ======================

class LineIn(BaseModel):
    product_id: uuid.UUID | None = None
    title: str
    qty: float = Field(1, gt=0)
    unit_price: int = Field(0, ge=0)
    discount_type: str = Field("amount", pattern="^(amount|percent)$")
    discount_value: float = Field(0, ge=0)
    tax_percent: float = Field(0, ge=0, le=100)


class NewPerson(BaseModel):
    name: str = Field(min_length=1)
    mobile: str | None = None


class ItemCreate(BaseModel):
    kind: str = Field("deal", pattern="^(deal|case)$")
    title: str = Field(min_length=1, max_length=300)
    pipeline_id: uuid.UUID | None = None
    stage_id: uuid.UUID | None = None
    person_id: uuid.UUID | None = None
    new_person: NewPerson | None = None
    company_id: uuid.UUID | None = None
    owner_id: uuid.UUID | None = None
    amount: int | None = Field(None, ge=0)
    tags: list[uuid.UUID] = []
    source_id: uuid.UUID | None = None
    referrer_person_id: uuid.UUID | None = None
    description: str | None = None
    expected_close_date: date | None = None
    priority: str = Field("normal", pattern="^(low|normal|high)$")
    external_ref: str | None = None
    custom: dict = {}
    lines: list[LineIn] = []


async def _person_for(session, user, np: NewPerson):
    """Quick-add «جستجو یا ایجاد»: a known mobile attaches the existing person."""
    parts = np.name.strip().split(maxsplit=1)
    try:
        p, _, _ = await people_svc.create_person(
            session, first_name=parts[0], last_name=parts[1] if len(parts) > 1 else None,
            phones=[people_svc.PhoneIn(np.mobile)] if np.mobile else [], owner_id=user.id, created_by=user.id,
            source="ui")
    except people_svc.DuplicateFound as e:
        return e.hits[0].id
    return p.id


@router.post("/items", status_code=201)
async def create_item(body: ItemCreate, user=Depends(current_user), session: AsyncSession = Depends(db)):
    try:
        if body.pipeline_id is None and body.stage_id is None:
            raise Conflict("کاریز را انتخاب کنید")
        pid = body.person_id
        if pid is None and body.new_person is not None:
            if not can(user, "people.manage"):
                raise svc.Forbidden("people.manage")
            pid = await _person_for(session, user, body.new_person)
        if pid is not None and body.company_id is None:
            link = (await session.execute(select(PersonCompany.company_id).where(
                PersonCompany.person_id == pid).order_by(PersonCompany.is_primary.desc()))).first()
            company_id = link[0] if link else None
        else:
            company_id = body.company_id
        pl_id = body.pipeline_id or (await svc.stage_of(session, body.stage_id)).pipeline_id
        custom = validate_custom(await defs_for(session, body.kind), body.custom, pl_id) if body.custom else {}
        it, created = await svc.create_item(
            session, kind=body.kind, title=body.title, pipeline_id=body.pipeline_id, stage_id=body.stage_id,
            person_id=pid, company_id=company_id, owner_id=body.owner_id, amount=body.amount, tags=body.tags,
            source_id=body.source_id, referrer_person_id=body.referrer_person_id, description=body.description,
            expected_close_date=body.expected_close_date, priority=body.priority, external_ref=body.external_ref,
            custom=custom, lines=[ln.model_dump() for ln in body.lines] or None, user=user)
    except (Conflict, svc.Forbidden) as e:
        raise _err(e)
    await session.commit()
    ex = await _extras(session, [it])
    return {**item_card(user, it, ex), "created": created}


@router.get("/items/{iid}")
async def get_item(iid: uuid.UUID, user=Depends(current_user), session: AsyncSession = Depends(db)):
    it = await _item(session, user, iid)
    ex = await _extras(session, [it])
    card = item_card(user, it, ex)
    pl = await svc.pipeline_of(session, it.pipeline_id)
    lines = await svc.get_lines(session, it.id)
    people = (await session.execute(select(ItemPerson, Person.display_name).join(
        Person, Person.id == ItemPerson.person_id).where(ItemPerson.item_id == it.id))).all()
    links = (await session.execute(select(I).join(ItemLink, ItemLink.linked_item_id == I.id).where(
        ItemLink.item_id == it.id, I.deleted_at.is_(None)))).scalars().all()
    lex = await _extras(session, links)
    person = None
    if it.person_id:
        p = await session.get(Person, it.person_id)
        phones = (await session.execute(select(ContactPhone).where(
            ContactPhone.owner_type == "person", ContactPhone.owner_id == it.person_id)
            .order_by(ContactPhone.is_primary.desc()))).scalars().all()
        person = {"id": str(p.id), "name": p.display_name, "vip": p.vip, "job_title": p.job_title,
                  "phones": [{"number": ph.number_raw, "norm": ph.number_norm, "kind": ph.kind,
                              "sms_opt_out": ph.sms_opt_out} for ph in phones]}
    company = None
    if it.company_id:
        c = await session.get(Company, it.company_id)
        company = {"id": str(c.id), "name": c.name}
    now = utcnow()
    last_act = it.last_activity_done_at or it.created_at
    rotten_days = None
    st = ex["stages"].get(it.stage_id)
    rotten_days = (st.rotten_days if st else None) or pl.global_rotten_days
    inactive = (now - last_act).days
    pinned = (await session.execute(select(Pin.id).where(Pin.user_id == user.id, Pin.entity_type == "pipeline_item",
                                                         Pin.entity_id == it.id))).first() is not None
    referrer = ex["people"].get(it.referrer_person_id)
    lost_reason = (await session.get(LostReason, it.lost_reason_id)).name if it.lost_reason_id else None
    return {
        **card, "description": it.description, "external_ref": it.external_ref,
        "related_user_ids": [str(u) for u in it.related_user_ids or []],
        "probability_manual": it.probability_manual, "amount_manual": it.amount_manual,
        "lines_total": svc.lines_sum(lines),
        "lines": [{"id": str(ln.id), "product_id": str(ln.product_id) if ln.product_id else None,
                   "title": ln.title_snapshot, "qty": float(ln.qty), "unit_price": ln.unit_price,
                   "discount_type": ln.discount_type, "discount_value": float(ln.discount_value),
                   "tax_percent": float(ln.tax_percent), "line_total": ln.line_total} for ln in lines]
        if _amount_visible(user, it) else [],
        "person": person, "company": company, "referrer": referrer,
        "referrer_person_id": str(it.referrer_person_id) if it.referrer_person_id else None,
        "people": [{"person_id": str(ip.person_id), "name": n, "role": ip.role} for ip, n in people],
        "links": [item_card(user, x, lex) for x in links],
        "lost_reason": lost_reason, "lost_note": it.lost_note,
        "lost_reason_id": str(it.lost_reason_id) if it.lost_reason_id else None,
        "pipeline": await _pipeline_out(session, pl),
        "profile": {"created_at": it.created_at.isoformat(), "age_days": (now - it.created_at).days,
                    "inactive_days": inactive, "rotten_days": rotten_days,
                    "inactive_alert": bool(rotten_days and inactive >= rotten_days)},
        "pinned": pinned,
        "can": {"edit": can(user, svc.MANAGE[it.kind]), "won": can(user, "deals.mark_won"),
                "lost": can(user, "deals.mark_lost"), "create_field": can(user, "settings.manage")},
        "payment_statuses": PAYMENT_STATUSES, "priorities": PRIORITIES,
    }


class ItemPatch(BaseModel):
    version: int | None = None
    data: dict


@router.patch("/items/{iid}")
async def patch_item(iid: uuid.UUID, body: ItemPatch, user=Depends(current_user), session: AsyncSession = Depends(db)):
    it = await _item(session, user, iid)
    data = dict(body.data)
    try:
        for k in ("owner_id", "person_id", "company_id", "source_id", "referrer_person_id"):
            if k in data and data[k]:
                data[k] = uuid.UUID(str(data[k]))
        if "related_user_ids" in data:
            data["related_user_ids"] = [uuid.UUID(str(x)) for x in data["related_user_ids"] or []]
        if "tags" in data:
            data["tags"] = [uuid.UUID(str(x)) for x in data["tags"] or []]
        if "expected_close_date" in data and data["expected_close_date"]:
            data["expected_close_date"] = date.fromisoformat(str(data["expected_close_date"])[:10])
        if "custom" in data:
            data["custom"] = validate_custom(await defs_for(session, it.kind), data["custom"], it.pipeline_id)
        if "amount" in data and not _amount_visible(user, it):
            raise svc.Forbidden("deals.see_others_amount")
        await svc.update_item(session, it, data, user=user, version=body.version)
    except ValueError:
        raise HTTPException(400, detail={"code": "bad_value", "message": "مقدار نامعتبر"})
    except (Conflict, svc.Forbidden) as e:
        raise _err(e)
    await session.commit()
    return await get_item(iid, user, session)


class MoveIn(BaseModel):
    stage_id: uuid.UUID
    version: int | None = None


@router.post("/items/{iid}/move")
async def move(iid: uuid.UUID, body: MoveIn, user=Depends(current_user), session: AsyncSession = Depends(db)):
    it = await _item(session, user, iid)
    try:
        await svc.move_stage(session, it, body.stage_id, user=user, version=body.version)
        st = await svc.stage_of(session, body.stage_id)
    except (Conflict, svc.Forbidden) as e:
        raise _err(e)
    await session.commit()
    ex = await _extras(session, [it])
    return {**item_card(user, it, ex), "offer_won": bool(st.is_final and it.kind == "deal")}


class WonIn(BaseModel):
    planned_action: str | None = Field(None, pattern="^(cancel|keep)$")
    version: int | None = None


class LostIn(BaseModel):
    reason_id: uuid.UUID | None = None
    note: str | None = None
    version: int | None = None


class VersionIn(BaseModel):
    version: int | None = None


async def _transition(session, user, iid, fn):
    it = await _item(session, user, iid)
    try:
        await fn(it)
    except (Conflict, svc.Forbidden, svc.NeedsConfirmation) as e:
        raise _err(e)
    await session.commit()
    return await get_item(iid, user, session)


@router.post("/items/{iid}/won")
async def won(iid: uuid.UUID, body: WonIn, user=Depends(current_user), session: AsyncSession = Depends(db)):
    return await _transition(session, user, iid, lambda it: svc.mark_won(
        session, it, user=user, planned_action=body.planned_action, version=body.version))


@router.post("/items/{iid}/lost")
async def lost(iid: uuid.UUID, body: LostIn, user=Depends(current_user), session: AsyncSession = Depends(db)):
    return await _transition(session, user, iid, lambda it: svc.mark_lost(
        session, it, body.reason_id, body.note, user=user, version=body.version))


@router.post("/items/{iid}/close")
async def close(iid: uuid.UUID, body: VersionIn, user=Depends(current_user), session: AsyncSession = Depends(db)):
    return await _transition(session, user, iid, lambda it: svc.close_case(session, it, user=user,
                                                                           version=body.version))


@router.post("/items/{iid}/reopen")
async def reopen(iid: uuid.UUID, body: VersionIn, user=Depends(current_user), session: AsyncSession = Depends(db)):
    return await _transition(session, user, iid, lambda it: svc.reopen(session, it, user=user,
                                                                       version=body.version))


class ConvertIn(BaseModel):
    pipeline_id: uuid.UUID
    title: str | None = None


@router.post("/items/{iid}/convert")
async def convert(iid: uuid.UUID, body: ConvertIn, user=Depends(current_user), session: AsyncSession = Depends(db)):
    it = await _item(session, user, iid)
    try:
        deal = await svc.convert_case_to_deal(session, it, body.pipeline_id, user=user, title=body.title)
    except (Conflict, svc.Forbidden) as e:
        raise _err(e)
    await session.commit()
    return {"deal_id": str(deal.id), "number": deal.number}


@router.post("/items/{iid}/duplicate", status_code=201)
async def duplicate(iid: uuid.UUID, user=Depends(current_user), session: AsyncSession = Depends(db)):
    it = await _item(session, user, iid)
    try:
        c = await svc.duplicate_item(session, it, user=user)
    except (Conflict, svc.Forbidden) as e:
        raise _err(e)
    await session.commit()
    return {"id": str(c.id), "number": c.number}


class MovePipelineIn(BaseModel):
    pipeline_id: uuid.UUID
    stage_id: uuid.UUID | None = None
    version: int | None = None


@router.post("/items/{iid}/move-pipeline")
async def move_pipeline(iid: uuid.UUID, body: MovePipelineIn, user=Depends(current_user),
                        session: AsyncSession = Depends(db)):
    it = await _item(session, user, iid)
    try:
        sid = body.stage_id or (await svc.first_stage(session, body.pipeline_id)).id
        await svc.move_stage(session, it, sid, user=user, version=body.version)
    except (Conflict, svc.Forbidden) as e:
        raise _err(e)
    await session.commit()
    return await get_item(iid, user, session)


@router.delete("/items/{iid}")
async def delete_item(iid: uuid.UUID, user=Depends(current_user), session: AsyncSession = Depends(db)):
    it = await _item(session, user, iid)
    try:
        await svc.soft_delete(session, it, user=user)
    except (Conflict, svc.Forbidden) as e:
        raise _err(e)
    await session.commit()
    return {"ok": True}


@router.put("/items/{iid}/lines")
async def put_lines(iid: uuid.UUID, lines: list[LineIn], keep_manual_amount: bool = False,
                    user=Depends(current_user), session: AsyncSession = Depends(db)):
    it = await _item(session, user, iid)
    if not _amount_visible(user, it):
        raise _err(svc.Forbidden("deals.see_others_amount"))
    try:
        await svc.set_lines(session, it, [ln.model_dump() for ln in lines], user=user,
                            keep_manual_amount=keep_manual_amount)
    except (Conflict, svc.Forbidden) as e:
        raise _err(e)
    await session.commit()
    return await get_item(iid, user, session)


class ItemPersonIn(BaseModel):
    person_id: uuid.UUID
    role: str | None = None


@router.post("/items/{iid}/people")
async def add_person(iid: uuid.UUID, body: ItemPersonIn, user=Depends(current_user),
                     session: AsyncSession = Depends(db)):
    it = await _item(session, user, iid)
    if not can(user, svc.MANAGE[it.kind]):
        raise _err(svc.Forbidden(svc.MANAGE[it.kind]))
    ex = (await session.execute(select(ItemPerson).where(ItemPerson.item_id == it.id,
                                                         ItemPerson.person_id == body.person_id))).scalar_one_or_none()
    if ex is None:
        session.add(ItemPerson(item_id=it.id, person_id=body.person_id, role=body.role))
    else:
        ex.role = body.role
    name = (await session.get(Person, body.person_id)).display_name
    write_audit(session, "update", entity_type="pipeline_items", entity_id=it.id, entity_label_=it.title,
                changes=[{"field": "people", "label": "افراد درگیر", "old": None, "new": name,
                          "old_display": "—", "new_display": f"{name}{' (' + body.role + ')' if body.role else ''}"}])
    await session.commit()
    return {"ok": True}


@router.delete("/items/{iid}/people/{pid}")
async def remove_person(iid: uuid.UUID, pid: uuid.UUID, user=Depends(current_user),
                        session: AsyncSession = Depends(db)):
    it = await _item(session, user, iid)
    if not can(user, svc.MANAGE[it.kind]):
        raise _err(svc.Forbidden(svc.MANAGE[it.kind]))
    await session.execute(delete(ItemPerson).where(ItemPerson.item_id == it.id, ItemPerson.person_id == pid))
    await session.commit()
    return {"ok": True}


class LinkIn(BaseModel):
    linked_item_id: uuid.UUID


@router.post("/items/{iid}/links")
async def add_link(iid: uuid.UUID, body: LinkIn, user=Depends(current_user), session: AsyncSession = Depends(db)):
    it = await _item(session, user, iid)
    other = await _item(session, user, body.linked_item_id)
    if other.id == it.id:
        raise _err(Conflict("یک مورد را نمی‌توان به خودش وصل کرد"))
    for a, b in ((it.id, other.id), (other.id, it.id)):
        if not (await session.execute(select(ItemLink.id).where(ItemLink.item_id == a,
                                                                ItemLink.linked_item_id == b))).first():
            session.add(ItemLink(item_id=a, linked_item_id=b))
    await session.commit()
    return {"ok": True}


@router.delete("/items/{iid}/links/{other}")
async def remove_link(iid: uuid.UUID, other: uuid.UUID, user=Depends(current_user),
                      session: AsyncSession = Depends(db)):
    await _item(session, user, iid)
    await session.execute(delete(ItemLink).where(or_(and_(ItemLink.item_id == iid, ItemLink.linked_item_id == other),
                                                     and_(ItemLink.item_id == other, ItemLink.linked_item_id == iid))))
    await session.commit()
    return {"ok": True}


@router.post("/items/{iid}/pin")
async def pin(iid: uuid.UUID, user=Depends(current_user), session: AsyncSession = Depends(db)):
    it = await _item(session, user, iid)
    ex = (await session.execute(select(Pin).where(Pin.user_id == user.id, Pin.entity_type == "pipeline_item",
                                                  Pin.entity_id == it.id))).scalar_one_or_none()
    if ex:
        await session.delete(ex)
    else:
        session.add(Pin(user_id=user.id, entity_type="pipeline_item", entity_id=it.id))
    await session.commit()
    return {"pinned": ex is None}


@router.get("/pins")
async def my_pins(user=Depends(current_user), session: AsyncSession = Depends(db)):
    ids = (await session.execute(select(Pin.entity_id).where(Pin.user_id == user.id,
                                                             Pin.entity_type == "pipeline_item"))).scalars().all()
    if not ids:
        return []
    rows = []
    for kind in ("deal", "case"):
        rows += (await session.execute(visible(select(I).where(I.id.in_(ids), I.kind == kind,
                                                                I.deleted_at.is_(None)), user, kind, I))).scalars().all()
    ex = await _extras(session, rows)
    return [item_card(user, r, ex) for r in rows]


# ====================== timeline and stage times ======================

@router.get("/items/{iid}/history")
async def history(iid: uuid.UUID, user=Depends(current_user), session: AsyncSession = Depends(db)):
    """«سابقه» tab: field changes from audit and stage moves. Activities, notes, SMS and club
    events join this list as their modules arrive (each registers a timeline source)."""
    it = await _item(session, user, iid)
    logs = (await session.execute(select(AuditLog).where(
        AuditLog.entity_type == "pipeline_items", AuditLog.entity_id == it.id)
        .order_by(AuditLog.created_at.desc()).limit(500))).scalars().all()
    out = []
    for lg in logs:
        changes = [c for c in (lg.changes or []) if c.get("field") not in ("stage_id", "pipeline_id",
                                                                             "stage_entered_at", "probability_manual",
                                                                             "amount_manual", "version")]
        if lg.action == "update" and not changes:
            continue
        lg.changes = changes
        out.append({"type": "audit", "at": lg.created_at.isoformat(), "actor": lg.actor_name,
                    "actor_type": lg.actor_type, "text": sentence(lg), "changes": changes, "action": lg.action})
    session.expunge_all()
    hist = (await session.execute(select(StageHistory).where(StageHistory.item_id == iid)
                                  .order_by(StageHistory.moved_at))).scalars().all()
    sids = {h.from_stage_id for h in hist if h.from_stage_id} | {h.to_stage_id for h in hist}
    names = dict((await session.execute(select(Stage.id, Stage.name).where(Stage.id.in_(sids)))).all()) if sids else {}
    pls = dict((await session.execute(select(Pipeline.id, Pipeline.name))).all())
    users = dict((await session.execute(select(User.id, User.full_name))).all())
    badges = {"api": "API", "sync": "همگام‌سازی", "automation": "اتوماسیون", "system": "سیستم"}
    for h in hist:
        who = users.get(h.moved_by) or badges.get(h.actor_type, "سیستم")
        if h.from_stage_id is None:
            text = f"{who} آن را در مرحله «{names.get(h.to_stage_id)}» کاریز «{pls.get(h.to_pipeline_id)}» ایجاد کرد"
        elif h.from_pipeline_id != h.to_pipeline_id:
            text = (f"{who} آن را از «{names.get(h.from_stage_id)}» ({pls.get(h.from_pipeline_id)}) به "
                    f"«{names.get(h.to_stage_id)}» ({pls.get(h.to_pipeline_id)}) منتقل کرد")
        else:
            text = f"{who} مرحله را از «{names.get(h.from_stage_id)}» به «{names.get(h.to_stage_id)}» تغییر داد"
        out.append({"type": "stage", "at": h.moved_at.isoformat(), "actor": who, "actor_type": h.actor_type,
                    "text": text})
    out.sort(key=lambda x: x["at"], reverse=True)
    return out


@router.get("/items/{iid}/stage-times")
async def stage_times(iid: uuid.UUID, user=Depends(current_user), session: AsyncSession = Depends(db)):
    """«مشاهده بیشتر» in نمایه فرصت: time spent in each stage, from stage_history."""
    it = await _item(session, user, iid)
    hist = (await session.execute(select(StageHistory).where(StageHistory.item_id == it.id)
                                  .order_by(StageHistory.moved_at))).scalars().all()
    end_of_life = it.won_at or it.lost_at or it.closed_at or utcnow()
    spent: dict = {}
    for i, h in enumerate(hist):
        nxt = hist[i + 1].moved_at if i + 1 < len(hist) else end_of_life
        spent[h.to_stage_id] = spent.get(h.to_stage_id, timedelta()) + max(nxt - h.moved_at, timedelta())
    names = dict((await session.execute(select(Stage.id, Stage.name).where(Stage.id.in_(list(spent))))).all()) \
        if spent else {}
    return [{"stage_id": str(k), "stage": names.get(k), "days": round(v.total_seconds() / 86400, 1)}
            for k, v in spent.items()]


# ====================== bulk ======================

class BulkIn(BaseModel):
    kind: str = Field("deal", pattern="^(deal|case)$")
    ids: list[uuid.UUID] = Field(min_length=1, max_length=1000)
    action: str = Field(pattern="^(stage|owner|tag_add|tag_remove|delete|send_sms)$")
    value: str | None = None


@router.post("/items/bulk")
async def bulk(body: BulkIn, user=Depends(current_user), session: AsyncSession = Depends(db)):
    if body.action == "send_sms":
        raise HTTPException(501, detail={"code": "not_yet", "message": "ارسال پیامک گروهی در بخش پیامک فعال می‌شود"})
    if len(body.ids) > 1 and not can(user, "bulk.edit"):
        raise _err(svc.Forbidden("bulk.edit"))
    if not can(user, svc.MANAGE[body.kind]):
        raise _err(svc.Forbidden(svc.MANAGE[body.kind]))
    items = (await session.execute(visible(select(I).where(I.id.in_(body.ids), I.kind == body.kind,
                                                            I.deleted_at.is_(None)), user, body.kind, I))).scalars().all()
    done, skipped = 0, []
    try:
        val = uuid.UUID(body.value) if body.value else None
    except ValueError:
        raise HTTPException(400, detail={"code": "bad_value", "message": "مقدار نامعتبر"})
    for it in items:
        try:
            if body.action == "stage":
                await svc.move_stage(session, it, val, user=user)
            elif body.action == "owner":
                await svc.update_item(session, it, {"owner_id": val}, user=user)
            elif body.action == "tag_add":
                if val not in (it.tags or []):
                    await svc.update_item(session, it, {"tags": [*(it.tags or []), val]}, user=user)
            elif body.action == "tag_remove":
                await svc.update_item(session, it, {"tags": [t for t in it.tags or [] if t != val]}, user=user)
            elif body.action == "delete":
                await svc.soft_delete(session, it, user=user)
            done += 1
        except Conflict as e:
            skipped.append({"id": str(it.id), "title": it.title, "reason": str(e)})
    write_audit(session, "bulk_update", entity_type="pipeline_items", entity_label_=body.action,
                meta={"bulk": True, "count": done, "action": body.action, "skipped": len(skipped)})
    await session.commit()
    return {"done": done, "skipped": skipped, "not_visible": len(body.ids) - len(items)}


# ---------------------------------------------------------------- shipment and printable label (Faraz feature 9)

class ShipmentIn(BaseModel):
    carrier: str | None = Field(None, max_length=80)
    tracking_code: str | None = Field(None, max_length=80)
    ship_from_city: str | None = Field(None, max_length=60)
    express: bool = False
    status: str | None = None          # shipped | delivered | None (leave as is)


def _ship_out(sh) -> dict | None:
    if sh is None:
        return None
    return {"carrier": sh.carrier, "tracking_code": sh.tracking_code, "ship_from_city": sh.ship_from_city, "express": sh.express,
            "daily_seq": sh.daily_seq, "label_printed_at": sh.label_printed_at, "shipped_at": sh.shipped_at, "delivered_at": sh.delivered_at}


@router.get("/items/{iid}/shipment")
async def get_shipment(iid: uuid.UUID, user=Depends(current_user), session: AsyncSession = Depends(db)):
    from app.modules.sync.models import Shipment
    it = await _item(session, user, iid)
    return _ship_out((await session.execute(select(Shipment).where(Shipment.item_id == it.id))).scalar_one_or_none())


@router.put("/items/{iid}/shipment")
async def put_shipment(iid: uuid.UUID, body: ShipmentIn, user=Depends(current_user), session: AsyncSession = Depends(db)):
    from app.modules.sync.models import Shipment
    from app.modules.sync.service import next_express_seq
    it = await _item(session, user, iid)
    if not can(user, svc.MANAGE[it.kind]):
        raise HTTPException(403, detail={"code": "forbidden", "message": "اجازه ویرایش این معامله را ندارید"})
    sh = (await session.execute(select(Shipment).where(Shipment.item_id == it.id))).scalar_one_or_none()
    if sh is None:
        sh = Shipment(item_id=it.id)
        session.add(sh)
    if body.express and not sh.daily_seq:
        sh.daily_seq, sh.seq_day = await next_express_seq(session), utcnow()
    sh.carrier, sh.tracking_code, sh.ship_from_city, sh.express = body.carrier, body.tracking_code, body.ship_from_city, body.express
    now = utcnow()
    if body.status == "shipped" and not sh.shipped_at:
        sh.shipped_at = now
    if body.status == "delivered":
        sh.shipped_at, sh.delivered_at = sh.shipped_at or now, sh.delivered_at or now
    await session.commit()
    return _ship_out(sh)


@router.get("/items/{iid}/label")
async def shipping_label(iid: uuid.UUID, user=Depends(current_user), session: AsyncSession = Depends(db)):
    """Everything the printable label needs; marks the label printed (first print time is kept)."""
    from app.modules.identity.models import Tenant
    from app.modules.people.models import Address
    from app.modules.sync.models import Shipment
    it = await _item(session, user, iid)
    sh = (await session.execute(select(Shipment).where(Shipment.item_id == it.id))).scalar_one_or_none()
    person = await session.get(Person, it.person_id) if it.person_id else None
    phone = addr = None
    if person:
        phone = (await session.execute(select(ContactPhone.number_raw).where(ContactPhone.owner_type == "person", ContactPhone.owner_id == person.id)
                                       .order_by(ContactPhone.is_primary.desc()).limit(1))).scalar_one_or_none()
        a = (await session.execute(select(Address).where(Address.owner_type == "person", Address.owner_id == person.id)
                                   .order_by(Address.is_default.desc()).limit(1))).scalar_one_or_none()
        if a:
            addr = {"province": a.province, "city": a.city, "line": a.address_line, "postal_code": a.postal_code}
    lines = await svc.get_lines(session, it.id)
    tenant = await session.get(Tenant, it.tenant_id)
    if sh is not None and sh.label_printed_at is None:
        sh.label_printed_at = utcnow()
        await session.commit()
    return {"number": it.number, "title": it.title, "external_ref": it.external_ref, "sender": tenant.name if tenant else "",
            "recipient": {"name": person.display_name if person else None, "phone": phone, "address": addr},
            "items": [{"title": ln.title_snapshot, "qty": float(ln.qty)} for ln in lines], "shipment": _ship_out(sh)}


# ---------------------------------------------------------------- at-a-glance numbers for the board hero

@router.get("/pipelines/{pid}/glance")
async def pipeline_glance(pid: uuid.UUID, user=Depends(current_user), session: AsyncSession = Depends(db)):
    """One row of numbers a manager reads before the board: open (count, sum, weighted), won/lost this month and the
    health flags (no next activity, overdue, stagnant, rotten). Only what the user may see; sums follow amount rights."""
    p = await session.get(Pipeline, pid)
    if p is None or p.tenant_id != svc.current_tenant_id():
        raise HTTPException(404, detail={"code": "not_found", "message": "کاریز پیدا نشد"})
    base = visible(select(I).where(I.tenant_id == svc.current_tenant_id(), I.pipeline_id == pid, I.deleted_at.is_(None)), user, p.kind, I)
    m0 = jalali.local_day_start_utc(jalali.month_bounds(jalali.tehran_today())[0])
    sub = base.subquery()
    o = sub.c.status == "open"
    row = (await session.execute(select(
        func.count().filter(o), func.count().filter(sub.c.status == "won", sub.c.won_at >= m0),
        func.count().filter(sub.c.status == "lost", sub.c.lost_at >= m0), func.count().filter(sub.c.status == "closed", sub.c.closed_at >= m0),
        func.count().filter(o, sub.c.has_next_activity.is_(False)), func.count().filter(o, sub.c.has_overdue.is_(True)),
        func.count().filter(o, sub.c.is_stagnant.is_(True)), func.count().filter(o, sub.c.is_rotten.is_(True)),
        func.count().filter(sub.c.created_at >= m0)))).one()
    asub = _amount_scope(base, user).subquery()
    ao = asub.c.status == "open"
    money = (await session.execute(select(
        func.coalesce(func.sum(asub.c.amount).filter(ao), 0),
        func.coalesce(func.sum(asub.c.amount * func.coalesce(asub.c.probability, 0) / 100).filter(ao), 0),
        func.coalesce(func.sum(asub.c.amount).filter(asub.c.status == "won", asub.c.won_at >= m0), 0)))).one()
    return {"kind": p.kind, "open": row[0], "won_month": row[1], "lost_month": row[2], "closed_month": row[3], "no_next": row[4],
            "overdue": row[5], "stagnant": row[6], "rotten": row[7], "new_month": row[8], "open_sum": int(money[0]),
            "weighted": int(money[1]), "won_sum": int(money[2]), "use_probability": p.use_probability,
            "month": jalali.month_name(jalali.tehran_today())}
