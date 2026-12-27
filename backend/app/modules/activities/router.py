"""Module 5 API: activity types, canned notes, activities (create, edit, complete,
postpone, reschedule, delete, bulk), list with time tabs, calendar, My day, timeline,
notes, comments, reactions and attachments."""
from datetime import date, datetime, time, timedelta
import mimetypes
import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.base import utcnow
from app.core.context import current_tenant_id
from app.core.deps import current_user, db, require
from app.core.visibility import can, visible
from app.modules.activities import service as svc
from app.modules.activities.models import (Activity, ActivityReminder, ActivityType, Attachment, CannedNote,
                                           CHANNELS, Comment, Note, OUTCOMES, Reaction, SOURCES)
from app.modules.activities.registry import visible_activities
from app.modules.identity.models import User
from app.modules.identity.service import Conflict
from app.modules.people.models import Company, ContactPhone, Person
from app.modules.pipelines.models import Pipeline, PipelineItem, Stage
from app.shared import filter_engine as fe
from app.shared import jalali
from app.shared.models import Notification
from app.shared.storage import storage

router = APIRouter(tags=["activities"])
A = Activity
PAGE = 50
MAX_UPLOAD = 20 * 1024 * 1024


def _err(e: Exception):
    if isinstance(e, svc.Forbidden):
        return HTTPException(403, detail={"code": "forbidden", "message": str(e)})
    if isinstance(e, Conflict):
        return HTTPException(409, detail={"code": "conflict", "message": str(e)})
    raise e


def _404(what="فعالیت"):
    return HTTPException(404, detail={"code": "not_found", "message": f"{what} پیدا نشد یا اجازه دیدنش را ندارید"})


def _t(s: str | None) -> time | None:
    if not s:
        return None
    try:
        h, m = s.split(":")[:2]
        return time(int(h), int(m))
    except ValueError:
        raise HTTPException(422, detail={"code": "bad_time", "message": "ساعت معتبر نیست"})


def _hm(t: time | None):
    return t.strftime("%H:%M") if t else None


async def _activity(session, user, aid) -> Activity:
    stmt = select(A).where(A.id == aid, A.tenant_id == current_tenant_id(), A.deleted_at.is_(None))
    a = (await session.execute(visible_activities(stmt, user))).scalar_one_or_none()
    if a is None:
        # activities of an item the user can see are visible from that item's timeline
        a = (await session.execute(select(A).where(A.id == aid, A.tenant_id == current_tenant_id(),
                                                   A.deleted_at.is_(None)))).scalar_one_or_none()
        if a is None or not await _sees_linked(session, user, a):
            raise _404()
    return a


async def _sees_linked(session, user, a: Activity) -> bool:
    for iid in svc.item_ids_of(a):
        it = await session.get(PipelineItem, iid)
        if it and (await session.execute(visible(select(PipelineItem.id).where(PipelineItem.id == iid),
                                                 user, it.kind, PipelineItem))).first():
            return True
    for M, ent, v in ((Person, "person", a.person_id), (Company, "company", a.company_id)):
        if v and (await session.execute(visible(select(M.id).where(M.id == v), user, ent, M))).first():
            return True
    return False


# ---------------- activity types and canned notes ----------------

def _type_out(t: ActivityType):
    return {"id": str(t.id), "name": t.name, "icon": t.icon, "color": t.color,
            "default_duration_min": t.default_duration_min, "is_contact": t.is_contact, "active": t.active,
            "show_in_form": t.show_in_form, "order": t.order,
            "outcomes": [{"value": o, "label": OUTCOMES.get(o, o)} for o in (t.outcomes or [])]}


@router.get("/activity-types")
async def list_types(include_inactive: bool = False, user=Depends(current_user), session: AsyncSession = Depends(db)):
    stmt = select(ActivityType).where(ActivityType.tenant_id == current_tenant_id())
    if not include_inactive:
        stmt = stmt.where(ActivityType.active.is_(True))
    rows = (await session.execute(stmt.order_by(ActivityType.order, ActivityType.name))).scalars().all()
    return {"types": [_type_out(t) for t in rows], "outcomes": OUTCOMES, "channels": CHANNELS,
            "postpone": {"1h": "یک ساعت", "3h": "سه ساعت", "1d": "یک روز", "2d": "دو روز", "1w": "یک هفته"}}


class TypeIn(BaseModel):
    name: str
    icon: str = "task"
    color: str = "#64748b"
    default_duration_min: int = 0
    is_contact: bool = False
    active: bool = True
    show_in_form: bool = True
    order: int | None = None
    outcomes: list[str] = []


@router.post("/activity-types", status_code=201)
async def create_type(body: TypeIn, user=Depends(require("settings.manage")), session: AsyncSession = Depends(db)):
    if not body.name.strip():
        raise HTTPException(422, detail={"code": "name", "message": "نام را وارد کنید"})
    n = (await session.execute(select(func.count()).select_from(ActivityType))).scalar()
    t = ActivityType(**{**body.model_dump(), "order": body.order if body.order is not None else n,
                        "outcomes": [o for o in body.outcomes if o in OUTCOMES]})
    session.add(t)
    await session.commit()
    return _type_out(t)


@router.patch("/activity-types/{tid}")
async def update_type(tid: uuid.UUID, body: TypeIn, user=Depends(require("settings.manage")),
                      session: AsyncSession = Depends(db)):
    t = await session.get(ActivityType, tid)
    if t is None or t.tenant_id != current_tenant_id():
        raise _404("نوع فعالیت")
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(t, k, [o for o in v if o in OUTCOMES] if k == "outcomes" else v)
    await session.commit()
    return _type_out(t)


class CannedIn(BaseModel):
    title: str
    body: str
    activity_type_id: uuid.UUID | None = None


def _canned_out(c):
    return {"id": str(c.id), "title": c.title, "body": c.body,
            "activity_type_id": str(c.activity_type_id) if c.activity_type_id else None}


@router.get("/canned-notes")
async def list_canned(user=Depends(current_user), session: AsyncSession = Depends(db)):
    rows = (await session.execute(select(CannedNote).where(CannedNote.tenant_id == current_tenant_id())
                                  .order_by(CannedNote.title))).scalars().all()
    return [_canned_out(c) for c in rows]


@router.post("/canned-notes", status_code=201)
async def create_canned(body: CannedIn, user=Depends(require("settings.manage")), session: AsyncSession = Depends(db)):
    c = CannedNote(**body.model_dump())
    session.add(c)
    await session.commit()
    return _canned_out(c)


@router.delete("/canned-notes/{cid}")
async def delete_canned(cid: uuid.UUID, user=Depends(require("settings.manage")), session: AsyncSession = Depends(db)):
    c = await session.get(CannedNote, cid)
    if c is None or c.tenant_id != current_tenant_id():
        raise _404("یادداشت آماده")
    await session.delete(c)
    await session.commit()
    return {"ok": True}


# ---------------- serialization ----------------

async def _lookups(session, acts: list[Activity]):
    tids = {a.type_id for a in acts}
    uids = {a.owner_id for a in acts} | {a.created_by for a in acts if a.created_by} | {a.done_by for a in acts if a.done_by}
    pids = {a.person_id for a in acts if a.person_id}
    cids = {a.company_id for a in acts if a.company_id}
    iids = {i for a in acts for i in svc.item_ids_of(a)}
    aids = [a.id for a in acts]

    async def m(Model, ids, *cols):
        if not ids:
            return {}
        return {r[0]: r for r in (await session.execute(select(Model.id, *cols).where(Model.id.in_(ids)))).all()}
    types = {t.id: t for t in (await session.execute(select(ActivityType).where(ActivityType.id.in_(tids)))).scalars()} \
        if tids else {}
    users = await m(User, uids, User.full_name)
    people = await m(Person, pids, Person.display_name)
    comps = await m(Company, cids, Company.name)
    items = await m(PipelineItem, iids, PipelineItem.title, PipelineItem.kind, PipelineItem.number, PipelineItem.status)
    mobiles = {}
    if pids:
        for oid, num in (await session.execute(select(ContactPhone.owner_id, ContactPhone.number_raw).where(
                ContactPhone.owner_type == "person", ContactPhone.owner_id.in_(pids), ContactPhone.kind == "mobile")
                .order_by(ContactPhone.owner_id, ContactPhone.is_primary.desc()))).all():
            mobiles.setdefault(oid, num)
    comments = dict((await session.execute(select(Comment.parent_id, func.count()).where(
        Comment.parent_id.in_(aids), Comment.deleted_at.is_(None)).group_by(Comment.parent_id))).all()) if aids else {}
    return dict(types=types, users=users, people=people, comps=comps, items=items, mobiles=mobiles, comments=comments)


def _row(a: Activity, lk: dict, user, now=None) -> dict:
    t = lk["types"].get(a.type_id)
    items = []
    for iid in svc.item_ids_of(a):
        r = lk["items"].get(iid)
        if r:
            items.append({"id": str(iid), "title": r[1], "kind": r[2], "number": r[3], "status": r[4]})
    return {
        "id": str(a.id), "title": a.title, "done": a.done,
        "type": {"id": str(a.type_id), "name": t.name, "icon": t.icon, "color": t.color,
                 "is_contact": t.is_contact} if t else None,
        "due_date": a.due_date.isoformat(), "due_time": _hm(a.due_time), "due_at": a.due_at.isoformat(),
        "duration_min": a.duration_min, "overdue": svc.is_overdue(a, now),
        "done_at": a.done_at.isoformat() if a.done_at else None,
        "has_description": bool(a.description), "has_result": bool(a.result), "result": a.result,
        "comments": lk["comments"].get(a.id, 0), "postponed_count": a.postponed_count,
        "chronic_delay": (a.postponed_count or 0) >= svc.CHRONIC_POSTPONES,
        "recurring": bool(a.recurrence_rule), "requires_result": a.requires_result, "source": a.source,
        "description": a.description, "created_at": a.created_at.isoformat(),
        "created_by_name": (lk["users"].get(a.created_by) or (None, None))[1],
        "done_by_name": (lk["users"].get(a.done_by) or (None, None))[1],
        "owner": {"id": str(a.owner_id), "name": (lk["users"].get(a.owner_id) or (None, ""))[1]},
        "person": {"id": str(a.person_id), "name": lk["people"].get(a.person_id, (None, ""))[1],
                   "mobile": lk["mobiles"].get(a.person_id)} if a.person_id else None,
        "company": {"id": str(a.company_id), "name": lk["comps"].get(a.company_id, (None, ""))[1]}
        if a.company_id else None,
        "deal": next((i for i in items if i["kind"] == "deal"), None),
        "case": next((i for i in items if i["kind"] == "case"), None),
        "items": items,
        "can_edit": svc.can_edit(user, a),
    }


async def _rows(session, user, acts):
    lk = await _lookups(session, acts)
    now = utcnow()
    return [_row(a, lk, user, now) for a in acts]


# ---------------- create / read / edit ----------------

class ReminderIn(BaseModel):
    offset_min: int = 15
    channel: str = "inapp"


class ActivityIn(BaseModel):
    type_id: uuid.UUID
    title: str | None = None
    description: str | None = None
    due_date: date
    due_time: str | None = None
    duration_min: int | None = None
    owner_id: uuid.UUID | None = None
    done: bool = False
    result: str | None = None
    outcome: str | None = None
    requires_result: bool = False
    person_id: uuid.UUID | None = None
    company_id: uuid.UUID | None = None
    item_id: uuid.UUID | None = None
    extra_item_ids: list[uuid.UUID] = []
    recurrence_rule: str | None = None
    reminders: list[ReminderIn] = []
    mentions: list[uuid.UUID] = []


def _needs_next(items):
    return [{"id": str(i.id), "title": i.title, "kind": i.kind} for i in items]


@router.post("/activities", status_code=201)
async def create_activity(body: ActivityIn, user=Depends(current_user), session: AsyncSession = Depends(db)):
    if body.owner_id and body.owner_id != user.id and not can(user, "activities.manage"):
        raise HTTPException(403, detail={"code": "forbidden", "message": "اجازه واگذاری فعالیت به دیگران را ندارید",
                                         "permission": "activities.manage"})
    data = body.model_dump(exclude={"due_time", "reminders", "mentions"})
    try:
        a = await svc.create_activity(session, user=user, due_time=_t(body.due_time),
                                      reminders=[r.model_dump() for r in body.reminders], mentions=body.mentions,
                                      **data)
    except Exception as e:  # noqa: BLE001
        raise _err(e)
    needs = []
    if a.done:
        needs = [i for i in await svc.recompute_items(session, svc.item_ids_of(a))
                 if i.status == "open" and not i.has_next_activity]
    await session.commit()
    return {**(await _rows(session, user, [a]))[0], "needs_next": _needs_next(needs)}


@router.get("/activities/{aid}")
async def get_activity(aid: uuid.UUID, user=Depends(current_user), session: AsyncSession = Depends(db)):
    a = await _activity(session, user, aid)
    row = (await _rows(session, user, [a]))[0]
    rem = (await session.execute(select(ActivityReminder).where(ActivityReminder.activity_id == a.id)
                                 .order_by(ActivityReminder.offset_min))).scalars().all()
    created_by = await session.get(User, a.created_by) if a.created_by else None
    return {**row, "description": a.description, "outcome": a.outcome, "type_id": str(a.type_id),
            "owner_id": str(a.owner_id), "person_id": str(a.person_id) if a.person_id else None,
            "company_id": str(a.company_id) if a.company_id else None,
            "item_id": str(a.item_id) if a.item_id else None,
            "extra_item_ids": [str(i) for i in a.extra_item_ids or []],
            "recurrence_rule": a.recurrence_rule, "recurrence_text": svc.describe_rule(a.recurrence_rule),
            "reminders": [{"offset_min": r.offset_min, "channel": r.channel, "sent": r.sent_at is not None}
                          for r in rem],
            "created_by": created_by.full_name if created_by else "سیستم",
            "created_at": a.created_at.isoformat(), "source_label": SOURCES.get(a.source),
            "comments_list": await _comments(session, "activity", a.id),
            "reactions": await _reactions(session, user, a.id),
            "attachments": await _attachments(session, "activity", a.id)}


class ActivityPatch(BaseModel):
    data: dict
    scope: str = "this"
    reminders: list[ReminderIn] | None = None


def _clean_patch(data: dict) -> dict:
    out = {}
    for k, v in data.items():
        if k == "due_date":
            out[k] = date.fromisoformat(v) if isinstance(v, str) else v
        elif k == "due_time":
            out[k] = _t(v)
        elif k in ("type_id", "owner_id", "person_id", "company_id", "item_id"):
            out[k] = uuid.UUID(str(v)) if v else None
        else:
            out[k] = v
    return out


@router.patch("/activities/{aid}")
async def patch_activity(aid: uuid.UUID, body: ActivityPatch, user=Depends(current_user),
                         session: AsyncSession = Depends(db)):
    a = await _activity(session, user, aid)
    data = _clean_patch(body.data)
    if data.get("owner_id") and data["owner_id"] != a.owner_id and data["owner_id"] != user.id \
            and not can(user, "activities.manage"):
        raise HTTPException(403, detail={"code": "forbidden", "message": "اجازه واگذاری فعالیت به دیگران را ندارید"})
    try:
        await svc.update_activity(session, a, data, user, scope=body.scope)
        if body.reminders is not None:
            await svc.set_reminders(session, a, [r.model_dump() for r in body.reminders])
    except Exception as e:  # noqa: BLE001
        raise _err(e)
    await session.commit()
    return (await _rows(session, user, [a]))[0]


class CompleteIn(BaseModel):
    result: str | None = None
    outcome: str | None = None


@router.post("/activities/{aid}/complete")
async def complete(aid: uuid.UUID, body: CompleteIn, user=Depends(current_user), session: AsyncSession = Depends(db)):
    a = await _activity(session, user, aid)
    try:
        res = await svc.complete(session, a, user, result=body.result, outcome=body.outcome)
    except Exception as e:  # noqa: BLE001
        raise _err(e)
    await session.commit()
    nxt = res["next"]
    return {"activity": (await _rows(session, user, [a]))[0],
            "next": (await _rows(session, user, [nxt]))[0] if nxt else None,
            "needs_next": _needs_next(res["needs_next"])}


@router.post("/activities/{aid}/uncomplete")
async def uncomplete(aid: uuid.UUID, user=Depends(current_user), session: AsyncSession = Depends(db)):
    a = await _activity(session, user, aid)
    try:
        await svc.uncomplete(session, a, user)
    except Exception as e:  # noqa: BLE001
        raise _err(e)
    await session.commit()
    return (await _rows(session, user, [a]))[0]


class PostponeIn(BaseModel):
    amount: str


@router.post("/activities/{aid}/postpone")
async def postpone(aid: uuid.UUID, body: PostponeIn, user=Depends(current_user), session: AsyncSession = Depends(db)):
    a = await _activity(session, user, aid)
    try:
        await svc.postpone(session, a, body.amount, user)
    except Exception as e:  # noqa: BLE001
        raise _err(e)
    await session.commit()
    return (await _rows(session, user, [a]))[0]


class RescheduleIn(BaseModel):
    due_date: date
    due_time: str | None = None
    keep_time: bool = False
    duration_min: int | None = None


@router.post("/activities/{aid}/reschedule")
async def reschedule(aid: uuid.UUID, body: RescheduleIn, user=Depends(current_user),
                     session: AsyncSession = Depends(db)):
    a = await _activity(session, user, aid)
    try:
        await svc.reschedule(session, a, body.due_date, ... if body.keep_time else _t(body.due_time), user,
                             duration_min=body.duration_min)
    except Exception as e:  # noqa: BLE001
        raise _err(e)
    await session.commit()
    return (await _rows(session, user, [a]))[0]


@router.delete("/activities/{aid}")
async def delete_activity(aid: uuid.UUID, scope: str = "this", user=Depends(current_user),
                          session: AsyncSession = Depends(db)):
    a = await _activity(session, user, aid)
    try:
        needs = await svc.delete_activity(session, a, user, scope=scope)
    except Exception as e:  # noqa: BLE001
        raise _err(e)
    await session.commit()
    return {"ok": True, "needs_next": _needs_next(needs)}


# ---------------- list with time tabs ----------------

TABS = {"past_to_today": "گذشته تا امروز", "overdue": "تاریخ گذشته", "today": "امروز", "tomorrow": "فردا",
        "week": "تا آخر هفته", "later": "تاریخ دیگر", "all": "همه"}


def overdue_clause(now=None):
    ln = svc.local_now(now)
    today, t = ln.date(), ln.time().replace(tzinfo=None)
    return and_(A.done.is_(False), or_(A.due_date < today,
                                        and_(A.due_date == today, A.due_time.is_not(None), A.due_time < t)))


def tab_clause(tab: str, now=None):
    today = svc.local_now(now).date()
    week_end = jalali.week_start(today) + timedelta(days=6)
    if tab == "past_to_today":
        return A.due_date <= today
    if tab == "overdue":
        return overdue_clause(now)
    if tab == "today":
        return A.due_date == today
    if tab == "tomorrow":
        return A.due_date == today + timedelta(days=1)
    if tab == "week":
        return and_(A.due_date >= today, A.due_date <= week_end)
    if tab == "later":
        return A.due_date > week_end
    return None


class QueryIn(BaseModel):
    tab: str = "past_to_today"
    type_ids: list[uuid.UUID] = []
    owner_id: uuid.UUID | None = None
    status: str = "open"            # open | done | all
    scope: str = "mine"             # mine | mine_to_others | all
    filter: dict | None = None
    q: str | None = None
    page: int = 1
    item_id: uuid.UUID | None = None
    person_id: uuid.UUID | None = None
    date_from: date | None = None
    date_to: date | None = None


def _base(user, body: QueryIn, with_tab=True):
    stmt = fe.apply_filter(select(A), body.filter, "activity")
    stmt = visible_activities(stmt, user)
    if body.scope == "mine":
        stmt = stmt.where(A.owner_id == user.id)
    elif body.scope == "mine_to_others":
        stmt = stmt.where(A.created_by == user.id, A.owner_id != user.id)
    if body.owner_id:
        stmt = stmt.where(A.owner_id == body.owner_id)
    if body.status == "open":
        stmt = stmt.where(A.done.is_(False))
    elif body.status == "done":
        stmt = stmt.where(A.done.is_(True))
    if body.type_ids:
        stmt = stmt.where(A.type_id.in_(body.type_ids))
    if body.q:
        stmt = stmt.where(A.title.ilike(f"%{body.q.strip()}%"))
    if body.item_id:
        stmt = stmt.where(svc._for_item(body.item_id))
    if body.person_id:
        stmt = stmt.where(A.person_id == body.person_id)
    if body.date_from:
        stmt = stmt.where(A.due_date >= body.date_from)
    if body.date_to:
        stmt = stmt.where(A.due_date <= body.date_to)
    if with_tab:
        c = tab_clause(body.tab)
        if c is not None:
            stmt = stmt.where(c)
    return stmt


@router.post("/activities/query")
async def query(body: QueryIn, user=Depends(current_user), session: AsyncSession = Depends(db)):
    if body.tab not in TABS:
        raise HTTPException(422, detail={"code": "tab", "message": "زبانه نامعتبر"})
    stmt = _base(user, body)
    total = (await session.execute(select(func.count()).select_from(stmt.subquery()))).scalar()
    order = (A.done_at.desc(),) if body.status == "done" else (
        (A.due_date.desc(), A.due_time.desc().nulls_last(), A.created_at.desc()) if body.status == "all"
        else (A.due_date, A.due_time.nulls_first(), A.created_at))
    acts = (await session.execute(stmt.order_by(*order).offset((max(body.page, 1) - 1) * PAGE)
                                  .limit(PAGE))).scalars().all()
    counts = {}
    for tab in ("overdue", "today", "tomorrow", "week"):
        b = body.model_copy(update={"tab": tab, "status": "open" if tab == "overdue" else body.status})
        counts[tab] = (await session.execute(select(func.count()).select_from(_base(user, b).subquery()))).scalar()
    return {"rows": await _rows(session, user, acts), "total": total, "page": body.page, "page_size": PAGE,
            "counts": counts, "tabs": TABS}


class BulkIn(BaseModel):
    ids: list[uuid.UUID]
    action: str                     # reschedule | reassign | done | delete
    due_date: date | None = None
    owner_id: uuid.UUID | None = None


@router.post("/activities/bulk")
async def bulk(body: BulkIn, user=Depends(current_user), session: AsyncSession = Depends(db)):
    if len(body.ids) > 1 and not can(user, "bulk.edit"):
        raise HTTPException(403, detail={"code": "forbidden", "message": "اجازه عملیات گروهی ندارید",
                                         "permission": "bulk.edit"})
    if body.action == "reassign" and not can(user, "activities.manage"):
        raise HTTPException(403, detail={"code": "forbidden", "message": "اجازه واگذاری فعالیت به دیگران را ندارید"})
    done, skipped = 0, []
    for aid in body.ids:
        try:
            a = await _activity(session, user, aid)
            if body.action == "reschedule" and body.due_date:
                await svc.reschedule(session, a, body.due_date, ..., user)
            elif body.action == "reassign" and body.owner_id:
                await svc.update_activity(session, a, {"owner_id": body.owner_id}, user)
            elif body.action == "done":
                await svc.complete(session, a, user)
            elif body.action == "delete":
                await svc.delete_activity(session, a, user)
            else:
                raise HTTPException(422, detail={"code": "action", "message": "عملیات نامعتبر"})
            done += 1
        except HTTPException as e:
            if e.status_code == 422:
                raise
            skipped.append({"id": str(aid), "reason": e.detail.get("message") if isinstance(e.detail, dict) else ""})
        except Conflict as e:
            skipped.append({"id": str(aid), "reason": str(e)})
    await session.commit()
    return {"done": done, "skipped": skipped}


# ---------------- calendar ----------------

@router.get("/activities-calendar")
async def calendar(start: date, end: date, owner_id: uuid.UUID | None = None, scope: str = "mine",
                   user=Depends(current_user), session: AsyncSession = Depends(db)):
    if (end - start).days > 62:
        raise HTTPException(422, detail={"code": "range", "message": "بازه تقویم حداکثر دو ماه است"})
    body = QueryIn(tab="all", status="all", scope="all" if owner_id else scope, owner_id=owner_id,
                   date_from=start, date_to=end)
    acts = (await session.execute(_base(user, body).order_by(A.due_date, A.due_time.nulls_first()))).scalars().all()
    return {"rows": await _rows(session, user, acts)}


# ---------------- My day (SPEC 5.2.3) ----------------

def _item_brief(it: PipelineItem, stage_name=None):
    return {"id": str(it.id), "title": it.title, "kind": it.kind, "number": it.number, "stage": stage_name,
            "health": {"no_next": not it.has_next_activity, "overdue": it.has_overdue, "stagnant": it.is_stagnant,
                       "rotten": it.is_rotten, "score": it.health_score, "color": svc.health_color(it.health_score)},
            "next_activity_at": it.next_activity_at.isoformat() if it.next_activity_at else None}


OVERDUE_CAP = 300


@router.get("/my-day")
async def my_day(user=Depends(current_user), session: AsyncSession = Depends(db)):
    ln = svc.local_now()
    today = ln.date()
    mine = select(A).where(A.tenant_id == current_tenant_id(), A.deleted_at.is_(None), A.owner_id == user.id)
    overdue_total = (await session.execute(select(func.count()).select_from(A).where(A.tenant_id == current_tenant_id(), A.deleted_at.is_(None), A.owner_id == user.id, overdue_clause()))).scalar_one()
    overdue = (await session.execute(mine.where(overdue_clause()).order_by(A.due_date, A.due_time).limit(OVERDUE_CAP))).scalars().all()      # a screen of thousands is useless; the full list is in «فعالیت‌ها»
    todays = (await session.execute(mine.where(A.due_date == today).order_by(A.due_time.nulls_first(),
                                                                              A.created_at))).scalars().all()
    # an activity shows once: overdue ones (including today's past hours) stay in the overdue box
    od_ids = {a.id for a in overdue}
    todays = [a for a in todays if a.id not in od_ids]
    rows = await _rows(session, user, list(overdue) + todays)
    by_id = {r["id"]: r for r in rows}
    items_q = select(PipelineItem, Stage.name).join(Stage, Stage.id == PipelineItem.stage_id).where(
        PipelineItem.tenant_id == current_tenant_id(), PipelineItem.deleted_at.is_(None),
        PipelineItem.status == "open", PipelineItem.owner_id == user.id)
    no_next = (await session.execute(items_q.where(PipelineItem.has_next_activity.is_(False))
                                     .order_by(PipelineItem.updated_at.desc()).limit(30))).all()
    unhealthy = (await session.execute(items_q.where(or_(PipelineItem.is_stagnant.is_(True),
                                                         PipelineItem.is_rotten.is_(True)))
                                       .order_by(PipelineItem.health_score.nulls_last()).limit(30))).all()
    mentions = (await session.execute(select(Notification).where(
        Notification.user_id == user.id, Notification.category == "mention", Notification.read_at.is_(None))
        .order_by(Notification.created_at.desc()).limit(20))).scalars().all()
    j = jalali.to_jalali(today)
    births = (await session.execute(select(Person.id, Person.display_name, Person.birthday).where(
        Person.tenant_id == current_tenant_id(), Person.deleted_at.is_(None), Person.vip.is_(True),
        Person.birthday.is_not(None), Person.owner_id == user.id))).all()
    vip_birthdays = []
    for pid, name, b in births:
        jb = jalali.to_jalali(b)
        if (jb.month, jb.day) == (j.month, j.day):
            vip_birthdays.append({"id": str(pid), "name": name})
    hours: dict[str, list] = {}
    for a in todays:
        hours.setdefault(a.due_time.strftime("%H") if a.due_time else "", []).append(by_id[str(a.id)])
    return {
        "date": today.isoformat(), "date_text": jalali.format_jalali_date(today),
        "overdue": [by_id[str(a.id)] for a in overdue],
        "overdue_total": overdue_total,
        "today": [by_id[str(a.id)] for a in todays],
        "today_by_hour": [{"hour": h or None, "rows": r} for h, r in sorted(hours.items())],
        "no_next": [_item_brief(it, st) for it, st in no_next],
        "unhealthy": [_item_brief(it, st) for it, st in unhealthy],
        "mentions": [{"id": str(n.id), "title": n.title, "link": n.link, "created_at": n.created_at.isoformat()}
                     for n in mentions],
        "goals": None,          # Module 11
        "club_tasks": [{"kind": "vip_birthday", "title": f"تولد {b['name']}", "person_id": b["id"]}
                       for b in vip_birthdays],
    }


# ---------------- timeline (activities + notes) ----------------

@router.get("/timeline")
async def timeline(item_id: uuid.UUID | None = None, person_id: uuid.UUID | None = None,
                   company_id: uuid.UUID | None = None, user=Depends(current_user), session: AsyncSession = Depends(db)):
    if not (item_id or person_id or company_id):
        raise HTTPException(422, detail={"code": "target", "message": "مورد را مشخص کنید"})
    # access is decided by the record: whoever sees the record sees its activities and notes
    for M, ent, v in ((Person, "person", person_id), (Company, "company", company_id)):
        if v and not (await session.execute(visible(select(M.id).where(M.id == v), user, ent, M))).first():
            raise _404("رکورد")
    if item_id:
        it = await session.get(PipelineItem, item_id)
        if it is None or not (await session.execute(visible(select(PipelineItem.id).where(
                PipelineItem.id == item_id), user, it.kind, PipelineItem))).first():
            raise _404("رکورد")
    conds = []
    if item_id:
        conds.append(svc._for_item(item_id))
    if person_id:
        conds.append(A.person_id == person_id)
    if company_id:
        conds.append(A.company_id == company_id)
    acts = (await session.execute(select(A).where(A.tenant_id == current_tenant_id(), A.deleted_at.is_(None),
                                                  or_(*conds)).order_by(A.due_at.desc()).limit(300))).scalars().all()
    nconds = [c for c in ((Note.item_id == item_id) if item_id else None,
                          (Note.person_id == person_id) if person_id else None,
                          (Note.company_id == company_id) if company_id else None) if c is not None]
    notes = (await session.execute(select(Note).where(Note.tenant_id == current_tenant_id(), Note.deleted_at.is_(None),
                                                      or_(*nconds)).order_by(Note.created_at.desc())
                                   .limit(300))).scalars().all()
    rows = await _rows(session, user, acts)
    planned = [r for r in rows if not r["done"]]
    planned.sort(key=lambda r: r["due_at"])
    return {"planned": planned, "done": [r for r in rows if r["done"]],
            "notes": [await _note_out(session, user, n) for n in notes]}


# ---------------- notes ----------------

class NoteIn(BaseModel):
    body: str
    person_id: uuid.UUID | None = None
    company_id: uuid.UUID | None = None
    item_id: uuid.UUID | None = None
    mentions: list[uuid.UUID] = []


async def _note_out(session, user, n: Note):
    author = await session.get(User, n.author_id) if n.author_id else None
    return {"id": str(n.id), "body": n.body, "hashtags": n.hashtags, "pinned": n.pinned,
            "author": author.full_name if author else "سیستم", "author_id": str(n.author_id) if n.author_id else None,
            "created_at": n.created_at.isoformat(), "comments": await _comments(session, "note", n.id),
            "reactions": await _reactions(session, user, n.id), "attachments": await _attachments(session, "note", n.id),
            "can_edit": user is not None and (n.author_id == user.id or can(user, "activities.manage"))}


@router.post("/notes", status_code=201)
async def create_note(body: NoteIn, user=Depends(current_user), session: AsyncSession = Depends(db)):
    try:
        n = await svc.add_note(session, user, body.body, mentions=body.mentions, person_id=body.person_id,
                               company_id=body.company_id, item_id=body.item_id)
    except Exception as e:  # noqa: BLE001
        raise _err(e)
    await session.commit()
    return await _note_out(session, user, n)


class NotePatch(BaseModel):
    body: str | None = None
    pinned: bool | None = None


async def _note(session, user, nid) -> Note:
    n = await session.get(Note, nid)
    if n is None or n.tenant_id != current_tenant_id() or n.deleted_at is not None:
        raise _404("یادداشت")
    return n


@router.patch("/notes/{nid}")
async def patch_note(nid: uuid.UUID, body: NotePatch, user=Depends(current_user), session: AsyncSession = Depends(db)):
    n = await _note(session, user, nid)
    if body.body is not None:
        if n.author_id != user.id and not can(user, "activities.manage"):
            raise HTTPException(403, detail={"code": "forbidden", "message": "فقط نویسنده می‌تواند یادداشت را ویرایش کند"})
        n.body = body.body.strip()
        n.hashtags = sorted(set(svc.MENTION.findall(n.body)))
        await svc.register_hashtags(session, n.hashtags)
    if body.pinned is not None:
        n.pinned = body.pinned
    await session.commit()
    return await _note_out(session, user, n)


@router.delete("/notes/{nid}")
async def delete_note(nid: uuid.UUID, user=Depends(current_user), session: AsyncSession = Depends(db)):
    n = await _note(session, user, nid)
    if n.author_id != user.id and not can(user, "activities.manage"):
        raise HTTPException(403, detail={"code": "forbidden", "message": "فقط نویسنده می‌تواند یادداشت را حذف کند"})
    n.deleted_at = utcnow()
    await session.commit()
    return {"ok": True}


# ---------------- comments, reactions, attachments ----------------

async def _comments(session, parent_type, pid):
    rows = (await session.execute(select(Comment, User.full_name).outerjoin(User, User.id == Comment.author_id).where(
        Comment.parent_type == parent_type, Comment.parent_id == pid, Comment.deleted_at.is_(None))
        .order_by(Comment.created_at))).all()
    return [{"id": str(c.id), "body": c.body, "author": name or "سیستم", "created_at": c.created_at.isoformat()}
            for c, name in rows]


async def _reactions(session, user, target_id):
    rows = (await session.execute(select(Reaction.emoji, func.count(), func.bool_or(Reaction.user_id == user.id))
                                  .where(Reaction.target_id == target_id).group_by(Reaction.emoji))).all()
    return [{"emoji": e, "count": c, "mine": bool(m)} for e, c, m in rows]


async def _attachments(session, target_type, tid):
    rows = (await session.execute(select(Attachment).where(Attachment.target_type == target_type,
                                                           Attachment.target_id == tid)
                                  .order_by(Attachment.created_at))).scalars().all()
    return [{"id": str(x.id), "name": x.name, "size": x.size, "mime": x.mime} for x in rows]


class CommentIn(BaseModel):
    parent_type: str
    parent_id: uuid.UUID
    body: str
    mentions: list[uuid.UUID] = []


async def _check_parent(session, user, parent_type, parent_id):
    if parent_type == "activity":
        await _activity(session, user, parent_id)
    elif parent_type == "note":
        await _note(session, user, parent_id)
    else:
        raise HTTPException(422, detail={"code": "type", "message": "نوع نامعتبر"})


@router.post("/comments", status_code=201)
async def create_comment(body: CommentIn, user=Depends(current_user), session: AsyncSession = Depends(db)):
    await _check_parent(session, user, body.parent_type, body.parent_id)
    try:
        await svc.add_comment(session, user, body.parent_type, body.parent_id, body.body, body.mentions)
    except Exception as e:  # noqa: BLE001
        raise _err(e)
    await session.commit()
    return await _comments(session, body.parent_type, body.parent_id)


class ReactionIn(BaseModel):
    target_type: str
    target_id: uuid.UUID
    emoji: str = Field(max_length=16)


@router.post("/reactions")
async def toggle_reaction(body: ReactionIn, user=Depends(current_user), session: AsyncSession = Depends(db)):
    await _check_parent(session, user, body.target_type, body.target_id)
    ex = (await session.execute(select(Reaction).where(Reaction.target_id == body.target_id,
                                                       Reaction.user_id == user.id,
                                                       Reaction.emoji == body.emoji))).scalar_one_or_none()
    if ex:
        await session.delete(ex)
    else:
        session.add(Reaction(target_type=body.target_type, target_id=body.target_id, user_id=user.id,
                             emoji=body.emoji))
    await session.commit()
    return await _reactions(session, user, body.target_id)


@router.post("/attachments", status_code=201)
async def upload_attachment(target_type: str = Form(...), target_id: uuid.UUID = Form(...),
                            file: UploadFile = File(...), user=Depends(current_user),
                            session: AsyncSession = Depends(db)):
    await _check_parent(session, user, target_type, target_id)
    data = await file.read()
    if len(data) > MAX_UPLOAD:
        raise HTTPException(413, detail={"code": "too_large", "message": "حجم فایل حداکثر ۲۰ مگابایت است"})
    att = Attachment(target_type=target_type, target_id=target_id, name=(file.filename or "file")[:300],
                     size=len(data), mime=file.content_type or mimetypes.guess_type(file.filename or "")[0],
                     uploaded_by=user.id, file_key="")
    session.add(att)
    await session.flush()
    att.file_key = storage().put(f"attachments/{current_tenant_id()}/{att.id}", data)
    await session.commit()
    return await _attachments(session, target_type, target_id)


@router.get("/attachments/{att_id}")
async def download_attachment(att_id: uuid.UUID, user=Depends(current_user), session: AsyncSession = Depends(db)):
    att = await session.get(Attachment, att_id)
    if att is None or att.tenant_id != current_tenant_id():
        raise _404("فایل")
    await _check_parent(session, user, att.target_type, att.target_id)
    from urllib.parse import quote
    return Response(storage().get(att.file_key), media_type=att.mime or "application/octet-stream",
                    headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(att.name)}"})


# ---------------- notes center (Didar «یادداشت‌ها») and the hashtag catalog ----------------

@router.get("/notes")
async def notes_center(author_id: uuid.UUID | None = None, hashtag: str | None = None, kind: str | None = None,
                       start: date | None = None, end: date | None = None, attachments: bool = False, related: bool = False,
                       q: str | None = None, sort: str = "-created_at", page: int = 1, size: int = 20,
                       user=Depends(current_user), session: AsyncSession = Depends(db)):
    """Every note the user may see, newest first: by author, hashtag, record kind (deal/case/person/company), date range,
    «with attachment» and «related to this user» (notes on records the author owns). Visibility follows the linked record."""
    from app.modules.activities.models import Note
    size = max(1, min(size, 100))
    stmt = select(Note).where(Note.tenant_id == current_tenant_id(), Note.deleted_at.is_(None))
    if not can(user, "visibility.see_all"):
        ok = []
        for k in ("deal", "case"):
            ok.append(Note.item_id.in_(visible(select(PipelineItem.id).where(PipelineItem.kind == k), user, k, PipelineItem)))
        ok.append(and_(Note.item_id.is_(None), Note.person_id.in_(visible(select(Person.id), user, "person", Person))))
        ok.append(and_(Note.item_id.is_(None), Note.person_id.is_(None), Note.company_id.in_(visible(select(Company.id), user, "company", Company))))
        stmt = stmt.where(or_(*ok))
    if author_id and not related:
        stmt = stmt.where(Note.author_id == author_id)
    if related and author_id:
        mine = select(PipelineItem.id).where(PipelineItem.owner_id == author_id)
        stmt = stmt.where(or_(Note.author_id == author_id, Note.item_id.in_(mine),
                              Note.person_id.in_(select(Person.id).where(Person.owner_id == author_id))))
    if hashtag:
        stmt = stmt.where(Note.hashtags.any(hashtag.lstrip("#")))
    if kind in ("deal", "case"):
        stmt = stmt.where(Note.item_id.in_(select(PipelineItem.id).where(PipelineItem.kind == kind)))
    elif kind == "person":
        stmt = stmt.where(Note.item_id.is_(None), Note.person_id.is_not(None))
    elif kind == "company":
        stmt = stmt.where(Note.item_id.is_(None), Note.person_id.is_(None), Note.company_id.is_not(None))
    if start:
        stmt = stmt.where(Note.created_at >= jalali.local_day_start_utc(start))
    if end:
        stmt = stmt.where(Note.created_at < jalali.local_day_start_utc(end + timedelta(days=1)))
    if attachments:
        stmt = stmt.where(Note.id.in_(select(Attachment.target_id).where(Attachment.target_type == "note")))
    if q:
        stmt = stmt.where(Note.body.ilike(f"%{q.strip()}%"))
    total = (await session.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
    order = Note.created_at.asc() if sort == "created_at" else Note.created_at.desc()
    rows = (await session.execute(stmt.order_by(Note.pinned.desc(), order).offset((max(page, 1) - 1) * size).limit(size))).scalars().all()
    items = []
    for n in rows:
        out = await _note_out(session, user, n)
        link = None
        if n.item_id:
            it = await session.get(PipelineItem, n.item_id)
            if it is not None:
                link = {"type": it.kind, "id": str(it.id), "title": it.title, "href": f"/{'deals' if it.kind == 'deal' else 'cases'}/{it.id}"}
        elif n.person_id:
            p = await session.get(Person, n.person_id)
            link = {"type": "person", "id": str(n.person_id), "title": p.display_name if p else "", "href": f"/people/{n.person_id}"}
        elif n.company_id:
            c = await session.get(Company, n.company_id)
            link = {"type": "company", "id": str(n.company_id), "title": c.name if c else "", "href": f"/companies/{n.company_id}"}
        items.append({**out, "link": link})
    since = jalali.local_day_start_utc(jalali.month_bounds(jalali.tehran_today())[0])
    base = select(func.count()).select_from(Note).where(Note.tenant_id == current_tenant_id(), Note.deleted_at.is_(None))
    stats = {"month": (await session.execute(base.where(Note.created_at >= since))).scalar_one(),
             "mine": (await session.execute(base.where(Note.author_id == user.id))).scalar_one(),
             "with_files": (await session.execute(base.where(Note.id.in_(select(Attachment.target_id).where(Attachment.target_type == "note"))))).scalar_one(),
             "pinned": (await session.execute(base.where(Note.pinned.is_(True)))).scalar_one()}
    return {"items": items, "total": total, "page": page, "size": size, "stats": stats}


class HashtagIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    active: bool = True


def _tag_name(s: str) -> str:
    n = s.strip().lstrip("#").replace(" ", "_")
    if not n:
        raise HTTPException(409, detail={"code": "conflict", "message": "عنوان هشتگ خالی است"})
    return n


@router.get("/hashtags")
async def list_hashtags(user=Depends(current_user), session: AsyncSession = Depends(db)):
    from app.modules.activities.models import Hashtag, Note
    tags = (await session.execute(select(Hashtag).where(Hashtag.tenant_id == current_tenant_id()).order_by(Hashtag.name))).scalars().all()
    use = dict((await session.execute(select(func.unnest(Note.hashtags).label("t"), func.count()).where(
        Note.tenant_id == current_tenant_id(), Note.deleted_at.is_(None)).group_by("t"))).all())
    return [{"id": str(t.id), "name": t.name, "active": t.active, "uses": use.get(t.name, 0)} for t in tags]


@router.post("/hashtags", status_code=201)
async def create_hashtag(body: HashtagIn, user=Depends(require("settings.manage")), session: AsyncSession = Depends(db)):
    from app.modules.activities.models import Hashtag
    name = _tag_name(body.name)
    if (await session.execute(select(Hashtag.id).where(Hashtag.tenant_id == current_tenant_id(), Hashtag.name == name))).first():
        raise HTTPException(409, detail={"code": "conflict", "message": "این هشتگ وجود دارد"})
    t = Hashtag(name=name, active=body.active)
    session.add(t)
    await session.commit()
    return {"id": str(t.id), "name": t.name, "active": t.active, "uses": 0}


@router.patch("/hashtags/{hid}")
async def update_hashtag(hid: uuid.UUID, body: HashtagIn, user=Depends(require("settings.manage")), session: AsyncSession = Depends(db)):
    """Renaming also rewrites the tag inside existing notes, so filters keep finding them."""
    from app.modules.activities.models import Hashtag, Note
    t = await session.get(Hashtag, hid)
    if t is None or t.tenant_id != current_tenant_id():
        raise _404("هشتگ")
    name = _tag_name(body.name)
    if name != t.name:
        if (await session.execute(select(Hashtag.id).where(Hashtag.tenant_id == current_tenant_id(), Hashtag.name == name))).first():
            raise HTTPException(409, detail={"code": "conflict", "message": "این هشتگ وجود دارد"})
        for n in (await session.execute(select(Note).where(Note.tenant_id == current_tenant_id(), Note.hashtags.any(t.name)))).scalars():
            n.body = n.body.replace(f"#{t.name}", f"#{name}")
            n.hashtags = sorted({name if x == t.name else x for x in n.hashtags})
        t.name = name
    t.active = body.active
    await session.commit()
    return {"id": str(t.id), "name": t.name, "active": t.active}


@router.delete("/hashtags/{hid}")
async def delete_hashtag(hid: uuid.UUID, user=Depends(require("settings.manage")), session: AsyncSession = Depends(db)):
    from app.modules.activities.models import Hashtag
    t = await session.get(Hashtag, hid)
    if t is None or t.tenant_id != current_tenant_id():
        raise _404("هشتگ")
    await session.delete(t)
    await session.commit()
    return {"ok": True}
