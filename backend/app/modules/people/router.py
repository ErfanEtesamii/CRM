"""Module 3 API: people, companies, groups, duplicates and merge, follow-up, import/export."""
import uuid

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import Response
from sqlalchemy import and_, delete, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import sentence, write_audit
from app.core.deps import current_user, db, require
from app.core.jobs import enqueue
from app.core.visibility import can, visibility_clause, visible, with_visibility_flag
from app.modules.identity.models import AuditLog, User
from app.modules.identity.service import Conflict
from app.modules.people import service as svc
from app.modules.people.models import (Address, Company, ContactEmail, ContactGroup, ContactGroupMember,
                                       ContactPhone, CustomerStats, FollowupRule, MergeCandidate, PERIODS,
                                       Person, PersonCompany, PHONE_KINDS)
from app.modules.pipelines.models import Pin
from app.modules.people.schemas import *  # noqa: F403
from app.shared import filter_engine as fe
from app.shared import io as sio
from app.shared import jalali
from app.shared.custom_fields import defs_for, register_defs
from app.shared.models import ExportJob, ImportJob
from app.shared.search import normalize_fa
from app.shared.storage import storage

router = APIRouter()
MANAGE = {"person": "people.manage", "company": "companies.manage"}


async def sync_custom_filters(session, entity: str):
    register_defs(entity, await defs_for(session, entity), svc.MODELS[entity],
                  "شخص:" if entity == "person" else "شرکت:")


fe.SYNC_HOOKS["person"] = lambda s: sync_custom_filters(s, "person")
fe.SYNC_HOOKS["company"] = lambda s: sync_custom_filters(s, "company")


def _404(what="شخص"):
    return HTTPException(404, detail={"code": "not_found", "message": f"{what} پیدا نشد یا اجازه دیدنش را ندارید"})


async def _get_visible(session, user, entity, oid):
    M = svc.MODELS[entity]
    obj = (await session.execute(visible(select(M).where(M.id == oid), user, entity, M))).scalar_one_or_none()
    if obj is None:
        raise _404("شخص" if entity == "person" else "شرکت")
    return obj


def _dup_out(hits):
    return [{"id": str(h.id), "score": h.score, "reasons": h.reasons, "title": h.title} for h in hits]


def _phones_in(lst):
    return [svc.PhoneIn(p.number, p.kind, p.is_primary, p.sms_opt_out) for p in lst or []]


def _addr_in(lst):
    return [svc.AddressIn(**a.model_dump()) for a in lst or []]


def _data(body, exclude=("force",)) -> dict:
    d = body.model_dump(exclude_unset=True, exclude=set(exclude))
    if "phones" in d:
        d["phones"] = _phones_in(body.phones)
    if "addresses" in d:
        d["addresses"] = _addr_in(body.addresses)
    if "companies" in d:
        d["companies"] = [svc.CompanyLinkIn(c.company_id, c.role, c.is_primary) for c in body.companies or []]
    if "related_user_ids" in d and d["related_user_ids"] is None:
        d["related_user_ids"] = []
    return d


# ---------------- list ----------------

async def _list(session, user, entity, body: QueryIn):
    M = svc.MODELS[entity]
    await sync_custom_filters(session, entity)
    base = select(M).where(M.deleted_at.is_(None))
    if body.q:
        qn = normalize_fa(body.q)
        base = base.where(or_(M.search_text.contains(qn), M.search_text.contains(
            svc.normalize_phone(body.q) or qn)))
    if body.group_id:
        base = base.where(M.id.in_(select(ContactGroupMember.member_id).where(
            ContactGroupMember.group_id == body.group_id)))
    base = fe.apply_filter(base, body.filter, entity, user, fe.Ctx(user_id=user.id))
    stmt = with_visibility_flag(base, user, entity, M)
    total = (await session.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
    sort_key = body.sort.lstrip("-")
    col = {"created_at": M.created_at, "name": M.search_name, "auto_code": M.auto_code,
           "updated_at": M.updated_at}.get(sort_key, M.created_at)
    stmt = stmt.order_by(col.desc() if body.sort.startswith("-") else col.asc(), M.id)
    rows = (await session.execute(stmt.offset((body.page - 1) * body.size).limit(body.size))).all()
    ids = [r[0].id for r in rows if r[1]]
    extra = await _list_extras(session, entity, ids)
    out = []
    for obj, is_visible in rows:
        title = obj.display_name if entity == "person" else obj.name
        if not is_visible:
            out.append({"id": None, "title": title, "masked": True})
            continue
        e = extra.get(obj.id, {})
        out.append({
            "id": str(obj.id), "title": title, "auto_code": obj.auto_code, "manual_code": obj.manual_code,
            "owner_id": str(obj.owner_id) if obj.owner_id else None, "owner": e.get("owner"), "vip": obj.vip,
            "mobile": e.get("mobile"), "email": e.get("email"), "city": e.get("city"),
            "groups": e.get("groups", []), "companies": e.get("companies", []),
            "created_at": obj.created_at.isoformat(), "custom": obj.custom or {},
            "job_title": getattr(obj, "job_title", None), "industry": getattr(obj, "industry", None),
            "ltv": e.get("ltv"), "orders_count": e.get("orders_count"), "last_purchase_at": e.get("last_purchase_at"),
            "club_tier": None, "system": bool(getattr(obj, "system_key", None)),
        })
    return {"items": out, "total": total, "page": body.page, "size": body.size}


async def _list_extras(session, entity, ids):
    if not ids:
        return {}
    out = {i: {} for i in ids}
    for oid, num in (await session.execute(select(ContactPhone.owner_id, ContactPhone.number_raw).where(
            ContactPhone.owner_type == entity, ContactPhone.owner_id.in_(ids))
            .order_by(ContactPhone.is_primary.desc()))).all():
        out[oid].setdefault("mobile", num)
    for oid, e in (await session.execute(select(ContactEmail.owner_id, ContactEmail.email).where(
            ContactEmail.owner_type == entity, ContactEmail.owner_id.in_(ids)))).all():
        out[oid].setdefault("email", e)
    for oid, c in (await session.execute(select(Address.owner_id, Address.city).where(
            Address.owner_type == entity, Address.owner_id.in_(ids)).order_by(Address.is_default.desc()))).all():
        if c:
            out[oid].setdefault("city", c)
    for oid, gid, name in (await session.execute(select(ContactGroupMember.member_id, ContactGroup.id,
                                                        ContactGroup.name).join(
            ContactGroup, ContactGroup.id == ContactGroupMember.group_id).where(
            ContactGroupMember.member_id.in_(ids)))).all():
        out[oid].setdefault("groups", []).append({"id": str(gid), "name": name})
    if entity == "person":
        for pid, cid, name in (await session.execute(select(PersonCompany.person_id, Company.id, Company.name).join(
                Company, Company.id == PersonCompany.company_id).where(PersonCompany.person_id.in_(ids)))).all():
            out[pid].setdefault("companies", []).append({"id": str(cid), "name": name})
        for st in (await session.execute(select(CustomerStats).where(CustomerStats.person_id.in_(ids)))).scalars():
            out[st.person_id].update(ltv=st.ltv, orders_count=st.orders_count,
                                     last_purchase_at=st.last_purchase_at.isoformat() if st.last_purchase_at else None)
    M = svc.MODELS[entity]
    for oid, owner in (await session.execute(select(M.id, User.full_name).join(User, User.id == M.owner_id)
                                             .where(M.id.in_(ids)))).all():
        out[oid]["owner"] = owner
    return out


@router.get("/contacts/stats", tags=["people"])
async def contact_stats(user=Depends(current_user), session: AsyncSession = Depends(db)):
    """At-a-glance numbers for the people/companies list header."""
    from datetime import datetime, timedelta, timezone
    from app.core.context import current_tenant_id
    since = datetime.now(timezone.utc) - timedelta(days=30)
    out = {}
    for entity in ("person", "company"):
        M = svc.MODELS[entity]
        stmt = visible(select(
            func.count(),
            func.count().filter(M.vip.is_(True)),
            func.count().filter(M.created_at >= since),
            func.count().filter(M.owner_id.is_(None)),
            func.count().filter(M.owner_id == user.id),
        ).where(M.deleted_at.is_(None), M.tenant_id == current_tenant_id()), user, entity, M)
        row = (await session.execute(stmt)).one()
        out[entity] = dict(zip(("total", "vip", "new_month", "no_owner", "mine"), row))
    return out


@router.post("/people/query", tags=["people"])
async def query_people(body: QueryIn, user=Depends(current_user), session: AsyncSession = Depends(db)):
    return await _list(session, user, "person", body)


@router.post("/companies/query", tags=["companies"])
async def query_companies(body: QueryIn, user=Depends(current_user), session: AsyncSession = Depends(db)):
    return await _list(session, user, "company", body)


# ---------------- profile ----------------

async def _contact_block(session, entity, oid):
    phones, emails, addrs = await svc._children(session, entity, oid)
    return {
        "phones": [{"id": str(p.id), "number": p.number_raw, "number_norm": p.number_norm, "kind": p.kind,
                    "kind_label": PHONE_KINDS.get(p.kind, p.kind), "is_primary": p.is_primary,
                    "sms_opt_out": p.sms_opt_out, "is_shared": p.is_shared}
                   for p in sorted(phones, key=lambda x: not x.is_primary)],
        "emails": [e.email for e in sorted(emails, key=lambda x: not x.is_primary)],
        "addresses": [{"id": str(a.id), "title": a.title, "province": a.province, "city": a.city,
                       "county": a.county, "address_line": a.address_line, "postal_code": a.postal_code,
                       "is_default": a.is_default} for a in sorted(addrs, key=lambda x: not x.is_default)],
    }


async def _groups_of(session, oid):
    return [{"id": str(g.id), "name": g.name} for g in (await session.execute(select(ContactGroup).join(
        ContactGroupMember, ContactGroupMember.group_id == ContactGroup.id).where(
        ContactGroupMember.member_id == oid).order_by(ContactGroup.sort, ContactGroup.name))).scalars()]


async def _followup_of(session, entity, oid):
    r = (await session.execute(select(FollowupRule).where(FollowupRule.entity == entity,
                                                          FollowupRule.entity_id == oid))).scalar_one_or_none()
    if not r or not r.active:
        return {"period": None, "label": "غیرفعال", "next_due_at": None}
    return {"period": r.period, "label": PERIODS[r.period],
            "next_due_at": r.next_due_at.isoformat() if r.next_due_at else None,
            "next_due_jalali": jalali.format_jalali_date(jalali.tehran_today(r.next_due_at)) if r.next_due_at else None}


async def _user_name(session, uid):
    if not uid:
        return None
    u = await session.get(User, uid)
    return u.full_name if u else None


@router.get("/people/{pid}", tags=["people"])
async def get_person(pid: uuid.UUID, user=Depends(current_user), session: AsyncSession = Depends(db)):
    raw = await session.get(Person, pid)
    if raw is not None and raw.merged_into_id:              # old URL -> survivor
        return {"merged_into_id": str(raw.merged_into_id)}
    p = await _get_visible(session, user, "person", pid)
    if p.deleted_at:
        raise _404()
    companies = [{"id": str(c.id), "name": c.name, "role": pc.role, "is_primary": pc.is_primary}
                 for pc, c in (await session.execute(select(PersonCompany, Company).join(
                     Company, Company.id == PersonCompany.company_id).where(PersonCompany.person_id == pid,
                                                                            Company.deleted_at.is_(None)))).all()]
    st = await session.get(CustomerStats, pid)
    referrer = await session.get(Person, p.referrer_person_id) if p.referrer_person_id else None
    defs = await defs_for(session, "person")
    pinned = (await session.execute(select(Pin.id).where(Pin.user_id == user.id, Pin.entity_type == "person",
                                                          Pin.entity_id == pid))).first() is not None
    return {
        "pinned": pinned,
        "id": str(p.id), "auto_code": p.auto_code, "manual_code": p.manual_code, "first_name": p.first_name,
        "last_name": p.last_name, "display_name": p.display_name, "name_raw": p.name_raw,
        "display_name_locked": p.display_name_locked, "job_title": p.job_title,
        "owner_id": str(p.owner_id) if p.owner_id else None, "owner": await _user_name(session, p.owner_id),
        "related_user_ids": [str(x) for x in p.related_user_ids or []], "vip": p.vip,
        "birthday": p.birthday.isoformat() if p.birthday else None,
        "birthday_jalali": jalali.format_jalali_date(p.birthday) if p.birthday else None,
        "gender": p.gender, "source_id": str(p.source_id) if p.source_id else None,
        "referrer": {"id": str(referrer.id), "name": referrer.display_name} if referrer else None,
        "avatar": p.avatar, "notes_summary": p.notes_summary, "custom": p.custom or {},
        "custom_defs": [{"id": str(d.id), "label": d.label, "type": d.type, "options": d.options}
                        for d in defs],
        "system": bool(p.system_key), "created_at": p.created_at.isoformat(),
        "created_by": await _user_name(session, p.created_by),
        **await _contact_block(session, "person", pid),
        "groups": await _groups_of(session, pid), "companies": companies,
        "followup": await _followup_of(session, "person", pid),
        "stats": {"ltv": st.ltv if st else 0, "orders_count": st.orders_count if st else 0,
                  "avg_order": st.avg_order if st else 0,
                  "last_purchase_at": st.last_purchase_at.isoformat() if st and st.last_purchase_at else None,
                  "channels": st.channels if st else [], "rfm_segment": p.rfm_segment},
        "club": None,                    # Module 8
        "deals": {"open": [], "all_count": 0}, "cases": {"open": [], "all_count": 0},   # Module 4
        "can_edit": can(user, "people.manage"),
    }


@router.post("/people", tags=["people"], status_code=201)
async def create_person(body: PersonCreate, user=Depends(require("people.manage")),
                        session: AsyncSession = Depends(db)):
    if body.force and not can(user, "people.create_duplicate"):
        raise HTTPException(403, detail={"code": "forbidden", "message": "اجازه ثبت شخص تکراری را ندارید",
                                         "permission": "people.create_duplicate"})
    d = _data(body)
    d.setdefault("owner_id", user.id)
    if d.get("owner_id") is None:
        d["owner_id"] = user.id
    try:
        p, _, hits = await svc.create_person(session, created_by=user.id, source="ui", force=body.force, **d)
    except svc.DuplicateFound as e:
        raise HTTPException(409, detail={"code": "duplicate", "message": str(e), "duplicates": _dup_out(e.hits),
                                         "can_force": can(user, "people.create_duplicate")})
    await session.commit()
    return {"id": str(p.id), "auto_code": p.auto_code, "similar": _dup_out([h for h in hits if h.score < 100])}


@router.post("/people/upsert", tags=["people"])
async def upsert_person(body: PersonIn, user=Depends(require("people.manage")), session: AsyncSession = Depends(db)):
    """API/sync create: a score-100 match returns the existing person instead of a copy."""
    from app.core.context import Actor, current_actor, set_actor
    a = current_actor()
    set_actor(Actor(type="api", id=a.id, name=a.name, ip=a.ip, user_agent=a.user_agent))
    d = _data(body)
    if d.get("owner_id") is None:
        d["owner_id"] = user.id
    p, created, _ = await svc.create_person(session, created_by=user.id, source="api", **d)
    await session.commit()
    return {"id": str(p.id), "auto_code": p.auto_code, "created": created}


@router.patch("/people/{pid}", tags=["people"])
async def patch_person(pid: uuid.UUID, body: PersonIn, user=Depends(require("people.manage")),
                       session: AsyncSession = Depends(db)):
    p = await _get_visible(session, user, "person", pid)
    await svc.update_person(session, p, _data(body))
    await session.commit()
    return {"ok": True}


@router.delete("/people/{pid}", tags=["people"])
async def delete_person(pid: uuid.UUID, user=Depends(require("people.manage")), session: AsyncSession = Depends(db)):
    p = await _get_visible(session, user, "person", pid)
    await svc.soft_delete(session, p, user.id)
    await session.commit()
    return {"ok": True}


@router.post("/people/{pid}/followup", tags=["people"])
async def set_followup(pid: uuid.UUID, body: FollowupIn, user=Depends(require("people.manage")),
                       session: AsyncSession = Depends(db)):
    p = await _get_visible(session, user, "person", pid)
    await svc.set_followup(session, "person", p.id, body.period, body.owner_id or p.owner_id or user.id)
    await session.commit()
    return await _followup_of(session, "person", pid)


@router.post("/companies/{cid}/followup", tags=["companies"])
async def set_company_followup(cid: uuid.UUID, body: FollowupIn, user=Depends(require("companies.manage")),
                               session: AsyncSession = Depends(db)):
    c = await _get_visible(session, user, "company", cid)
    await svc.set_followup(session, "company", c.id, body.period, body.owner_id or c.owner_id or user.id)
    await session.commit()
    return await _followup_of(session, "company", cid)


async def _history(session, table, oid, tab):
    q = select(AuditLog).where(AuditLog.entity_type == table, AuditLog.entity_id == oid)
    logs = (await session.execute(q.order_by(AuditLog.created_at.desc()).limit(200))).scalars().all()
    return [{"id": str(l.id), "at": l.created_at.isoformat(), "at_jalali": jalali.format_jalali_datetime(l.created_at),
             "sentence": sentence(l), "actor_type": l.actor_type, "action": l.action, "changes": l.changes}
            for l in logs]


@router.get("/people/{pid}/history", tags=["people"])
async def person_history(pid: uuid.UUID, user=Depends(current_user), session: AsyncSession = Depends(db)):
    await _get_visible(session, user, "person", pid)
    return {"changes": await _history(session, "people", pid, "changes"),
            "activities": [], "notes": [], "attachments": []}       # filled by Modules 4-5


@router.post("/people/sms-opt-out", tags=["people"])
async def sms_opt_out(body: OptOutIn, user=Depends(require("people.manage")), session: AsyncSession = Depends(db)):
    n = await svc.set_sms_opt_out(session, body.number, body.opt_out)
    await session.commit()
    return {"updated": n}


# ---------------- companies ----------------

@router.get("/companies/{cid}", tags=["companies"])
async def get_company(cid: uuid.UUID, user=Depends(current_user), session: AsyncSession = Depends(db)):
    raw = await session.get(Company, cid)
    if raw is not None and raw.merged_into_id:
        return {"merged_into_id": str(raw.merged_into_id)}
    c = await _get_visible(session, user, "company", cid)
    if c.deleted_at:
        raise _404("شرکت")
    people = []
    rows = (await session.execute(with_visibility_flag(
        select(Person, PersonCompany.role).join(PersonCompany, PersonCompany.person_id == Person.id)
        .where(PersonCompany.company_id == cid, Person.deleted_at.is_(None)), user, "person", Person))).all()
    for p, role, vis in rows:
        people.append({"id": str(p.id) if vis else None, "name": p.display_name, "role": role if vis else None,
                       "masked": not vis})
    defs = await defs_for(session, "company")
    pinned = (await session.execute(select(Pin.id).where(Pin.user_id == user.id, Pin.entity_type == "company",
                                                          Pin.entity_id == cid))).first() is not None
    return {
        "pinned": pinned,
        "id": str(c.id), "auto_code": c.auto_code, "manual_code": c.manual_code, "name": c.name,
        "economic_code": c.economic_code, "national_id": c.national_id, "registration_no": c.registration_no,
        "industry": c.industry, "owner_id": str(c.owner_id) if c.owner_id else None,
        "owner": await _user_name(session, c.owner_id), "vip": c.vip, "notes_summary": c.notes_summary,
        "custom": c.custom or {}, "custom_defs": [{"id": str(d.id), "label": d.label, "type": d.type,
                                                  "options": d.options} for d in defs],
        "created_at": c.created_at.isoformat(), "created_by": await _user_name(session, c.created_by),
        **await _contact_block(session, "company", cid), "groups": await _groups_of(session, cid),
        "people": people, "followup": await _followup_of(session, "company", cid),
        "deals": {"open": [], "all_count": 0}, "cases": {"open": [], "all_count": 0},
        "can_edit": can(user, "companies.manage"),
    }


@router.post("/companies", tags=["companies"], status_code=201)
async def create_company(body: CompanyCreate, user=Depends(require("companies.manage")),
                         session: AsyncSession = Depends(db)):
    if body.force and not can(user, "people.create_duplicate"):
        raise HTTPException(403, detail={"code": "forbidden", "message": "اجازه ثبت شرکت تکراری را ندارید"})
    d = _data(body)
    if d.get("owner_id") is None:
        d["owner_id"] = user.id
    try:
        c, _, hits = await svc.create_company(session, created_by=user.id, force=body.force, **d)
    except svc.DuplicateFound as e:
        raise HTTPException(409, detail={"code": "duplicate", "message": "این شرکت قبلاً ثبت شده است",
                                         "duplicates": _dup_out(e.hits),
                                         "can_force": can(user, "people.create_duplicate")})
    await session.commit()
    return {"id": str(c.id), "auto_code": c.auto_code, "similar": _dup_out([h for h in hits if h.score < 100])}


@router.patch("/companies/{cid}", tags=["companies"])
async def patch_company(cid: uuid.UUID, body: CompanyIn, user=Depends(require("companies.manage")),
                        session: AsyncSession = Depends(db)):
    c = await _get_visible(session, user, "company", cid)
    await svc.update_company(session, c, _data(body))
    await session.commit()
    return {"ok": True}


@router.delete("/companies/{cid}", tags=["companies"])
async def delete_company(cid: uuid.UUID, user=Depends(require("companies.manage")),
                         session: AsyncSession = Depends(db)):
    c = await _get_visible(session, user, "company", cid)
    await svc.soft_delete(session, c, user.id)
    await session.commit()
    return {"ok": True}


@router.get("/companies/{cid}/history", tags=["companies"])
async def company_history(cid: uuid.UUID, user=Depends(current_user), session: AsyncSession = Depends(db)):
    await _get_visible(session, user, "company", cid)
    return {"changes": await _history(session, "companies", cid, "changes"),
            "activities": [], "notes": [], "attachments": []}


# ---------------- duplicates check, bulk ----------------

@router.post("/people/check-duplicates", tags=["people"])
async def check_duplicates(body: DupCheckIn, user=Depends(current_user), session: AsyncSession = Depends(db)):
    hits = await svc.find_duplicates(session, body.entity, body.phones, body.emails, body.name,
                                     [body.city] if body.city else [], national_id=body.national_id,
                                     exclude_ids=[body.exclude_id] if body.exclude_id else [])
    M = svc.MODELS[body.entity]
    vis_ids = set()
    if hits:
        vis_ids = set((await session.execute(visible(select(M.id).where(M.id.in_([h.id for h in hits])),
                                                     user, body.entity, M))).scalars())
    return [{**d, "visible": uuid.UUID(d["id"]) in vis_ids} for d in _dup_out(hits)]


async def _bulk(session, user, entity, body: BulkIn):
    M = svc.MODELS[entity]
    if body.action == "enroll_club":
        if entity != "person":
            raise Conflict("عضویت در باشگاه فقط برای اشخاص ممکن است")
        from app.modules.club import service as club_svc
        from app.modules.club.models import ClubMember
        objs = (await session.execute(visible(select(M).where(M.id.in_(body.ids), M.deleted_at.is_(None)),
                                              user, entity, M))).scalars().all()
        already = {pid for pid in (await session.execute(select(ClubMember.person_id).where(
            ClubMember.person_id.in_([o.id for o in objs])))).scalars().all()}
        joined = skipped = 0
        for o in objs:
            if o.id in already:
                continue
            m = await club_svc.ensure_member(session, o, via="staff")
            if m is None:
                skipped += 1
            else:
                joined += 1
        await session.commit()
        return {"affected": joined, "already_member": len(already), "skipped_no_mobile": skipped}
    if body.action != "add_group" and body.action != "remove_group" and not can(user, "bulk.edit") \
            and len(body.ids) > 1:
        raise HTTPException(403, detail={"code": "forbidden", "message": "ویرایش گروهی مجاز نیست",
                                         "permission": "bulk.edit"})
    objs = (await session.execute(visible(select(M).where(M.id.in_(body.ids), M.deleted_at.is_(None)),
                                          user, entity, M))).scalars().all()
    n = 0
    for o in objs:
        if body.action == "add_group":
            if not body.group_id:
                raise Conflict("گروه انتخاب نشده است")
            g = await session.get(ContactGroup, body.group_id)
            if not g or g.entity != entity:
                raise Conflict("گروه معتبر نیست")
            if not (await session.execute(select(ContactGroupMember).where(
                    ContactGroupMember.group_id == g.id, ContactGroupMember.member_id == o.id))).first():
                session.add(ContactGroupMember(group_id=g.id, member_id=o.id))
                n += 1
        elif body.action == "remove_group":
            r = await session.execute(delete(ContactGroupMember).where(
                ContactGroupMember.group_id == body.group_id, ContactGroupMember.member_id == o.id))
            n += r.rowcount
        elif body.action == "change_owner":
            u = await session.get(User, body.owner_id) if body.owner_id else None
            if not u or not u.is_active:
                raise Conflict("مسئول جدید معتبر نیست")
            o.owner_id = u.id
            n += 1
        elif body.action in ("set_vip", "unset_vip"):
            o.vip = body.action == "set_vip"
            n += 1
        elif body.action == "delete":
            if getattr(o, "system_key", None):
                continue
            await svc.soft_delete(session, o, user.id)
            n += 1
    await session.commit()
    return {"affected": n, "skipped": len(body.ids) - len(objs)}


@router.post("/people/bulk", tags=["people"])
async def bulk_people(body: BulkIn, user=Depends(require("people.manage")), session: AsyncSession = Depends(db)):
    return await _bulk(session, user, "person", body)


@router.post("/companies/bulk", tags=["companies"])
async def bulk_companies(body: BulkIn, user=Depends(require("companies.manage")),
                         session: AsyncSession = Depends(db)):
    return await _bulk(session, user, "company", body)


# ---------------- groups ----------------

@router.get("/contact-groups", tags=["people"])
async def list_groups(entity: str = "person", user=Depends(current_user), session: AsyncSession = Depends(db)):
    rows = (await session.execute(select(ContactGroup, func.count(ContactGroupMember.member_id)).outerjoin(
        ContactGroupMember, ContactGroupMember.group_id == ContactGroup.id).where(ContactGroup.entity == entity)
        .group_by(ContactGroup.id).order_by(ContactGroup.sort, ContactGroup.name))).all()
    return [{"id": str(g.id), "name": g.name, "sort": g.sort, "count": n} for g, n in rows]


@router.post("/contact-groups", tags=["people"], status_code=201)
async def create_group(body: GroupIn, user=Depends(require("settings.manage")), session: AsyncSession = Depends(db)):
    g = ContactGroup(entity=body.entity, name=body.name.strip(), sort=body.sort)
    session.add(g)
    await session.commit()
    return {"id": str(g.id)}


@router.patch("/contact-groups/{gid}", tags=["people"])
async def rename_group(gid: uuid.UUID, body: GroupIn, user=Depends(require("settings.manage")),
                       session: AsyncSession = Depends(db)):
    g = await session.get(ContactGroup, gid)
    if g is None:
        raise _404("گروه")
    g.name, g.sort = body.name.strip(), body.sort
    await session.commit()
    return {"ok": True}


@router.delete("/contact-groups/{gid}", tags=["people"])
async def delete_group(gid: uuid.UUID, user=Depends(require("settings.manage")), session: AsyncSession = Depends(db)):
    g = await session.get(ContactGroup, gid)
    if g is None:
        raise _404("گروه")
    await session.delete(g)
    await session.commit()
    return {"ok": True}


# ---------------- merge ----------------

def _merge_value(session_obj, f):
    v = getattr(session_obj, f)
    if v is None or v == "":
        return None
    return v.isoformat() if hasattr(v, "isoformat") else (str(v) if isinstance(v, uuid.UUID) else v)


@router.get("/merge/preview", tags=["merge"])
async def merge_preview(entity: str, a: uuid.UUID, b: uuid.UUID, user=Depends(current_user),
                        session: AsyncSession = Depends(db)):
    if not can(user, MANAGE.get(entity, "settings.manage")):
        raise HTTPException(403, detail={"code": "forbidden", "message": "شما اجازه این کار را ندارید"})
    A = await _get_visible(session, user, entity, a)
    B = await _get_visible(session, user, entity, b)
    names = {}
    for o in (A, B):
        if o.owner_id:
            names[str(o.owner_id)] = await _user_name(session, o.owner_id)
    fields = []
    for f, label in svc.merge_fields(entity).items():
        va, vb = _merge_value(A, f), _merge_value(B, f)
        def disp(v):
            if f == "owner_id":
                return names.get(v, v)
            if isinstance(v, bool):
                return "بله" if v else "خیر"
            if f == "gender" and v:
                return {"male": "آقا", "female": "خانم"}.get(v, v)
            if f == "birthday" and v:
                from datetime import date as _d
                return jalali.format_jalali_date(_d.fromisoformat(v))
            return v
        fields.append({"field": f, "label": label, "a": va, "b": vb, "a_display": disp(va), "b_display": disp(vb),
                       "differs": va != vb})
    return {
        "a": {"id": str(A.id), "title": A.display_name if entity == "person" else A.name, "auto_code": A.auto_code,
              **await _contact_block(session, entity, A.id), "system": bool(getattr(A, "system_key", None))},
        "b": {"id": str(B.id), "title": B.display_name if entity == "person" else B.name, "auto_code": B.auto_code,
              **await _contact_block(session, entity, B.id), "system": bool(getattr(B, "system_key", None))},
        "fields": fields,
        "moves_from_b": await svc.merge_preview(session, entity, A, B),
        "moves_from_a": await svc.merge_preview(session, entity, B, A),
    }


@router.post("/merge", tags=["merge"])
async def do_merge(body: MergeIn, user=Depends(current_user), session: AsyncSession = Depends(db)):
    if not can(user, MANAGE[body.entity]):
        raise HTTPException(403, detail={"code": "forbidden", "message": "شما اجازه این کار را ندارید"})
    await _get_visible(session, user, body.entity, body.survivor_id)
    await _get_visible(session, user, body.entity, body.loser_id)
    moved = await svc.merge(session, body.entity, body.survivor_id, body.loser_id, body.choices, user.id)
    await session.commit()
    return {"survivor_id": str(body.survivor_id), "moved": moved}


@router.get("/merge-candidates", tags=["merge"])
async def list_candidates(entity: str = "person", status: str = "open", user=Depends(require("people.manage")),
                          session: AsyncSession = Depends(db)):
    M = svc.MODELS[entity]
    title = Person.display_name if entity == "person" else Company.name
    rows = (await session.execute(select(MergeCandidate).where(MergeCandidate.entity == entity,
                                                               MergeCandidate.status == status)
                                  .order_by(MergeCandidate.score.desc(), MergeCandidate.created_at.desc())
                                  .limit(500))).scalars().all()
    ids = {i for r in rows for i in (r.a_id, r.b_id)}
    vis = dict((await session.execute(visible(select(M.id, title).where(M.id.in_(ids), M.deleted_at.is_(None)),
                                              user, entity, M))).all()) if ids else {}
    return [{"id": str(r.id), "score": r.score, "reasons": r.reasons,
             "a": {"id": str(r.a_id), "title": vis[r.a_id]}, "b": {"id": str(r.b_id), "title": vis[r.b_id]},
             "created_at": r.created_at.isoformat()} for r in rows if r.a_id in vis and r.b_id in vis]


@router.post("/merge-candidates/{mid}/dismiss", tags=["merge"])
async def dismiss_candidate(mid: uuid.UUID, user=Depends(require("people.manage")),
                            session: AsyncSession = Depends(db)):
    from app.core.base import utcnow
    r = await session.get(MergeCandidate, mid)
    if r is None:
        raise _404("مورد")
    r.status, r.resolved_by, r.resolved_at = "dismissed", user.id, utcnow()
    await session.commit()
    return {"ok": True}


# ---------------- import ----------------

def _job_out(j: ImportJob):
    return {"id": str(j.id), "entity": j.entity, "filename": j.filename, "status": j.status, "total": j.total,
            "processed": j.processed, "counts": j.counts, "dry_run_counts": j.dry_run_counts,
            "has_errors": bool(j.error_file_key), "headers": j.headers, "header_row": j.header_row, "mapping": j.mapping, "options": j.options,
            "created_at": j.created_at.isoformat(), "finished_at": j.finished_at.isoformat() if j.finished_at else None}


def _import_perm(user, entity):
    spec = sio.IMPORTERS.get(entity)
    if spec is None:
        raise _404("نوع ورود اطلاعات")
    if not can(user, spec.permission):
        raise HTTPException(403, detail={"code": "forbidden", "message": "اجازه ورود اطلاعات را ندارید",
                                         "permission": spec.permission})


@router.post("/imports/{entity}/upload", tags=["import"])
async def import_upload(entity: str, file: UploadFile = File(...), user=Depends(current_user),
                        session: AsyncSession = Depends(db)):
    _import_perm(user, entity)
    data = await file.read()
    if len(data) > 20 * 1024 * 1024:
        raise HTTPException(413, detail={"code": "too_large", "message": "حجم فایل بیش از ۲۰ مگابایت است"})
    try:
        job, info = await sio.upload(session, entity, file.filename or "file.xlsx", data, user.id)
    except sio.RowError as e:
        raise HTTPException(400, detail={"code": "bad_file", "message": str(e)})
    await session.commit()
    return {**_job_out(job), **info, "dedupe_keys": sio.DEDUPE_KEYS, "on_match": sio.ON_MATCH}


async def _job(session, user, jid) -> ImportJob:
    j = await session.get(ImportJob, jid)
    if j is None:
        raise _404("ورود اطلاعات")
    _import_perm(user, j.entity)
    return j


@router.post("/imports/{jid}/dry-run", tags=["import"])
async def import_dry_run(jid: uuid.UUID, body: ImportRunIn, user=Depends(current_user),
                         session: AsyncSession = Depends(db)):
    j = await _job(session, user, jid)
    if j.status != "uploaded":
        raise Conflict("این فایل قبلاً وارد شده است")
    try:
        return await sio.dry_run(session, j, body.mapping, body.options)
    except sio.RowError as e:
        raise HTTPException(400, detail={"code": "bad_options", "message": str(e)})


@router.post("/imports/{jid}/run", tags=["import"])
async def import_run(jid: uuid.UUID, body: ImportRunIn, user=Depends(current_user),
                     session: AsyncSession = Depends(db)):
    j = await _job(session, user, jid)
    if j.status != "uploaded":
        raise Conflict("این فایل قبلاً وارد شده است")
    try:
        j.mapping, j.options = {str(k): v for k, v in body.mapping.items() if v}, sio.validate_options(body.options)
    except sio.RowError as e:
        raise HTTPException(400, detail={"code": "bad_options", "message": str(e)})
    j.status = "queued"
    await session.commit()
    await enqueue("import_job", str(j.id))
    await session.refresh(j)
    return _job_out(j)


@router.get("/imports", tags=["import"])
async def list_imports(user=Depends(require("people.import")), session: AsyncSession = Depends(db)):
    rows = (await session.execute(select(ImportJob).order_by(ImportJob.created_at.desc()).limit(100))).scalars()
    return [_job_out(j) for j in rows]


@router.get("/imports/{jid}", tags=["import"])
async def get_import(jid: uuid.UUID, user=Depends(current_user), session: AsyncSession = Depends(db)):
    return _job_out(await _job(session, user, jid))


@router.get("/imports/{jid}/errors", tags=["import"])
async def import_errors(jid: uuid.UUID, user=Depends(current_user), session: AsyncSession = Depends(db)):
    j = await _job(session, user, jid)
    if not j.error_file_key:
        raise _404("فایل خطا")
    return Response(storage().get(j.error_file_key),
                    media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="import-errors-{j.id}.xlsx"'})


@router.post("/imports/{jid}/undo", tags=["import"])
async def import_undo(jid: uuid.UUID, user=Depends(current_user), session: AsyncSession = Depends(db)):
    j = await _job(session, user, jid)
    try:
        n = await sio.undo_import(session, j)
    except sio.RowError as e:
        raise Conflict(str(e))
    await session.commit()
    return {"removed": n}


# ---------------- export ----------------

def _exp_out(j: ExportJob, names):
    return {"id": str(j.id), "entity": j.entity, "entity_label": sio.EXPORTERS[j.entity].label if j.entity in
            sio.EXPORTERS else j.entity, "status": j.status, "count": j.count,
            "created_at": j.created_at.isoformat(), "created_at_jalali": jalali.format_jalali_datetime(j.created_at),
            "user": names.get(j.created_by), "expires_at": j.expires_at.isoformat() if j.expires_at else None,
            "downloadable": j.status == "done" and bool(j.file_key)}


@router.get("/exports/columns/{entity}", tags=["export"])
async def export_columns(entity: str, user=Depends(current_user), session: AsyncSession = Depends(db)):
    spec = sio.EXPORTERS.get(entity)
    if spec is None:
        raise _404("نوع خروجی")
    cols = await sio.export_columns(session, spec)
    return [{"key": k, "label": v, "default": k in spec.columns} for k, v in cols.items()]


@router.post("/exports", tags=["export"])
async def create_export(body: ExportIn, user=Depends(current_user), session: AsyncSession = Depends(db)):
    spec = sio.EXPORTERS[body.entity]
    if not can(user, spec.permission):
        raise HTTPException(403, detail={"code": "forbidden", "message": "اجازه خروجی گرفتن را ندارید",
                                         "permission": spec.permission})
    try:
        if body.filter:
            await fe.sync_entity(session, body.entity)
            fe.compile_filter(body.filter, body.entity, fe.Ctx(user_id=user.id))     # validate now
        j = await sio.create_export(session, user, body.entity, body.filter, body.columns)
    except sio.RowError as e:
        raise HTTPException(400, detail={"code": "bad_export", "message": str(e)})
    await session.commit()
    await enqueue("export_job", str(j.id))
    await session.refresh(j)
    return _exp_out(j, {user.id: user.full_name})


@router.get("/exports", tags=["export"])
async def list_exports(user=Depends(current_user), session: AsyncSession = Depends(db)):
    q = select(ExportJob).order_by(ExportJob.created_at.desc()).limit(200)
    if not can(user, "settings.manage"):
        q = q.where(ExportJob.created_by == user.id)
    rows = (await session.execute(q)).scalars().all()
    names = dict((await session.execute(select(User.id, User.full_name))).all())
    return [_exp_out(j, names) for j in rows]


@router.get("/exports/{eid}/download", tags=["export"])
async def download_export(eid: uuid.UUID, user=Depends(current_user), session: AsyncSession = Depends(db)):
    j = await session.get(ExportJob, eid)
    if j is None or (j.created_by != user.id and not can(user, "settings.manage")):
        raise _404("فایل خروجی")
    if not can(user, sio.EXPORTERS[j.entity].permission):
        raise HTTPException(403, detail={"code": "forbidden", "message": "اجازه خروجی گرفتن را ندارید"})
    if j.status != "done" or not j.file_key:
        raise Conflict("فایل آماده نیست یا منقضی شده است")
    write_audit(session, "export", entity_type=j.entity, entity_label_=sio.EXPORTERS[j.entity].label,
                meta={"job_id": str(j.id), "download": True})
    await session.commit()
    return Response(storage().get(j.file_key),
                    media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="{j.entity}-export-{str(j.id)[:8]}.xlsx"'})


# ---------------------------------------------------------------- pins (SPEC 13.1 shortcuts)
# Reuses the same `pins` table as /items/{id}/pin (pipelines module), with entity_type "person" / "company".

async def _toggle_pin(session, user, entity_type: str, record_id) -> dict:
    ex = (await session.execute(select(Pin).where(Pin.user_id == user.id, Pin.entity_type == entity_type,
                                                  Pin.entity_id == record_id))).scalar_one_or_none()
    if ex:
        await session.delete(ex)
    else:
        session.add(Pin(user_id=user.id, entity_type=entity_type, entity_id=record_id))
    await session.commit()
    return {"pinned": ex is None}


@router.post("/people/{pid}/pin", tags=["people"])
async def pin_person(pid: uuid.UUID, user=Depends(current_user), session: AsyncSession = Depends(db)):
    await _get_visible(session, user, "person", pid)
    return await _toggle_pin(session, user, "person", pid)


@router.post("/companies/{cid}/pin", tags=["companies"])
async def pin_company(cid: uuid.UUID, user=Depends(current_user), session: AsyncSession = Depends(db)):
    await _get_visible(session, user, "company", cid)
    return await _toggle_pin(session, user, "company", cid)
