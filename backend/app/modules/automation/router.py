"""Module 9 API: rules (+ test, runs), cadences, assignment rules."""
import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.base import utcnow
from app.core.context import current_tenant_id
from app.core.deps import db, require
from app.modules.automation import assignment, cadence, engine
from app.modules.automation.actions import ACTIONS
from app.modules.automation.models import (APPLIES_ON, ASSIGN_METHODS, RUN_STATUSES, AssignmentLog, AssignmentRule,
                                           AutomationRule, AutomationRun, CadenceTemplate)
from app.modules.identity.models import User
from app.modules.identity.service import Conflict
from app.modules.pipelines.models import Stage
from app.shared import filter_engine as fe

router = APIRouter(tags=["automation"])
M = require("automation.manage")
A = require("assignment.manage")


def _404(what="مورد"):
    return HTTPException(404, detail={"code": "not_found", "message": f"{what} پیدا نشد"})


async def _get(session, model, id_, what):
    o = await session.get(model, id_)
    if o is None or getattr(o, "tenant_id", current_tenant_id()) != current_tenant_id() or getattr(o, "deleted_at", None):
        raise _404(what)
    return o


# ---------------------------------------------------------------- meta

@router.get("/automation/meta")
async def meta(user=Depends(M)):
    return {
        "triggers": [{"type": d.type, "label": d.label, "params": d.params} for d in engine.TRIGGERS.values()],
        "actions": [{"type": d.type, "label": d.label, "group": d.group, "params": d.params} for d in ACTIONS.values()],
        "time_sources": [{"key": s.key, "label": s.label, "entity": s.entity, "kind": s.kind}
                         for s in engine.TIME_SOURCES.values()],
        "units": ["minutes", "hours", "days", "business_days", "weeks"],
        "statuses": RUN_STATUSES, "assign_methods": ASSIGN_METHODS, "applies_on": APPLIES_ON}


# ---------------------------------------------------------------- rules

class RuleIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str | None = None
    active: bool = True
    trigger: dict
    conditions: dict | None = None
    actions: list[dict]
    run_as_user_id: uuid.UUID | None = None
    max_runs_per_item: int | None = Field(default=None, ge=1)


async def _rule_out(session, r: AutomationRule, with_runs=True) -> dict:
    last = (await session.execute(select(AutomationRun.status, AutomationRun.started_at).where(
        AutomationRun.rule_id == r.id).order_by(AutomationRun.started_at.desc()).limit(1))).first()
    cnt = (await session.execute(select(AutomationRun.status, func.count()).where(AutomationRun.rule_id == r.id)
                                 .group_by(AutomationRun.status))).all()
    return {"id": str(r.id), "name": r.name, "description": r.description, "active": r.active, "trigger": r.trigger,
            "conditions": r.conditions, "actions": r.actions, "run_as_user_id": str(r.run_as_user_id) if r.run_as_user_id else None,
            "max_runs_per_item": r.max_runs_per_item, "version": r.version,
            "summary": await engine.describe_rule(session, r), "counts": {s: c for s, c in cnt},
            "last_run": {"status": last[0], "at": last[1]} if last else None}


def _check(body: RuleIn):
    errs = engine.validate_rule(body.model_dump())
    if errs:
        raise HTTPException(422, detail={"code": "invalid_rule", "message": errs[0], "errors": errs})


@router.get("/automation/rules")
async def list_rules(user=Depends(M), session: AsyncSession = Depends(db)):
    rows = (await session.execute(select(AutomationRule).where(
        AutomationRule.tenant_id == current_tenant_id(), AutomationRule.deleted_at.is_(None))
        .order_by(AutomationRule.created_at))).scalars().all()
    return [await _rule_out(session, r) for r in rows]


@router.post("/automation/rules", status_code=201)
async def create_rule(body: RuleIn, user=Depends(M), session: AsyncSession = Depends(db)):
    _check(body)
    r = AutomationRule(**body.model_dump(), created_by=user.id)
    session.add(r)
    await session.flush()
    if r.active:
        await engine.ensure_watermark(session, r.id)
    out = await _rule_out(session, r)
    await session.commit()
    return out


@router.get("/automation/rules/{rid}")
async def get_rule(rid: uuid.UUID, user=Depends(M), session: AsyncSession = Depends(db)):
    return await _rule_out(session, await _get(session, AutomationRule, rid, "قانون"))


@router.put("/automation/rules/{rid}")
async def update_rule(rid: uuid.UUID, body: RuleIn, user=Depends(M), session: AsyncSession = Depends(db)):
    _check(body)
    r = await _get(session, AutomationRule, rid, "قانون")
    was_active = r.active
    if (r.trigger, r.conditions, r.actions) != (body.trigger, body.conditions, body.actions):
        r.version += 1                       # waiting runs keep their own snapshot
    for k, v in body.model_dump().items():
        setattr(r, k, v)
    if was_active and not r.active:
        await engine.cancel_waiting(session, r.id, "rule_disabled")
    if r.active and not was_active:
        await engine.ensure_watermark(session, r.id)
    await session.flush()
    out = await _rule_out(session, r)
    await session.commit()
    return out


@router.post("/automation/rules/{rid}/toggle")
async def toggle_rule(rid: uuid.UUID, user=Depends(M), session: AsyncSession = Depends(db)):
    r = await _get(session, AutomationRule, rid, "قانون")
    r.active = not r.active
    if r.active:
        await engine.ensure_watermark(session, r.id)
    else:
        await engine.cancel_waiting(session, r.id, "rule_disabled")
    await session.commit()
    return {"active": r.active}


@router.delete("/automation/rules/{rid}", status_code=204)
async def delete_rule(rid: uuid.UUID, user=Depends(M), session: AsyncSession = Depends(db)):
    r = await _get(session, AutomationRule, rid, "قانون")
    r.deleted_at, r.active = utcnow(), False
    await engine.cancel_waiting(session, r.id, "rule_deleted")
    await session.commit()


class TestIn(BaseModel):
    rule: RuleIn
    entity: str
    entity_id: uuid.UUID


@router.post("/automation/rules/test")
async def test_rule(body: TestIn, user=Depends(M), session: AsyncSession = Depends(db)):
    if body.entity not in fe.REGISTRY:
        raise HTTPException(422, detail={"code": "bad_entity", "message": "نوع رکورد نامعتبر است"})
    out = await engine.dry_run(session, body.rule.model_dump(), body.entity, body.entity_id, user)
    await session.rollback()
    return out


def _run_out(r: AutomationRun, rule_name=None) -> dict:
    return {"id": str(r.id), "rule_id": str(r.rule_id), "rule_name": rule_name, "status": r.status,
            "entity_type": r.entity_type, "entity_id": str(r.entity_id) if r.entity_id else None,
            "current_step": r.current_step, "steps": len(r.actions_snapshot or []), "attempts": r.attempts,
            "resume_at": r.resume_at, "started_at": r.started_at, "finished_at": r.finished_at, "log": r.log}


@router.get("/automation/runs")
async def list_runs(rule_id: uuid.UUID | None = None, status: str | None = None, entity_id: uuid.UUID | None = None,
                    page: int = 1, user=Depends(M), session: AsyncSession = Depends(db)):
    q = select(AutomationRun, AutomationRule.name).join(AutomationRule, AutomationRule.id == AutomationRun.rule_id).where(
        AutomationRun.tenant_id == current_tenant_id())
    if rule_id:
        q = q.where(AutomationRun.rule_id == rule_id)
    if status:
        q = q.where(AutomationRun.status == status)
    if entity_id:
        q = q.where(AutomationRun.entity_id == entity_id)
    total = (await session.execute(select(func.count()).select_from(q.subquery()))).scalar_one()
    rows = (await session.execute(q.order_by(AutomationRun.started_at.desc()).limit(50).offset((page - 1) * 50))).all()
    return {"total": total, "items": [_run_out(r, n) for r, n in rows]}


@router.post("/automation/runs/{run_id}/retry")
async def retry_run(run_id: uuid.UUID, user=Depends(M), session: AsyncSession = Depends(db)):
    r = await _get(session, AutomationRun, run_id, "اجرا")
    if r.status != "failed":
        raise Conflict("فقط اجرای ناموفق دوباره امتحان می‌شود")
    r.status, r.attempts, r.resume_at, r.finished_at = "waiting", 0, utcnow(), None
    await session.commit()
    return {"ok": True}


@router.post("/automation/runs/{run_id}/cancel")
async def cancel_run(run_id: uuid.UUID, user=Depends(M), session: AsyncSession = Depends(db)):
    r = await _get(session, AutomationRun, run_id, "اجرا")
    if r.status not in ("waiting", "queued"):
        raise Conflict("این اجرا در انتظار نیست")
    r.status, r.finished_at, r.resume_at = "cancelled", utcnow(), None
    await session.commit()
    return {"ok": True}


# ---------------------------------------------------------------- cadences

class CadenceIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    steps: list[dict]
    on_stage_exit: str = "cancel_open"
    active: bool = True


def _cad_check(body: CadenceIn):
    errs = cadence.validate_steps(body.steps)
    if body.on_stage_exit not in ("cancel_open", "keep"):
        errs.append("رفتار خروج از مرحله نامعتبر است")
    if errs:
        raise HTTPException(422, detail={"code": "invalid_cadence", "message": errs[0], "errors": errs})


async def _cad_out(session, c: CadenceTemplate) -> dict:
    stages = (await session.execute(select(Stage.id, Stage.name).where(Stage.cadence_template_id == c.id))).all()
    return {"id": str(c.id), "name": c.name, "steps": c.steps, "on_stage_exit": c.on_stage_exit, "active": c.active,
            "stages": [{"id": str(i), "name": n} for i, n in stages]}


@router.get("/cadences")
async def list_cadences(user=Depends(M), session: AsyncSession = Depends(db)):
    rows = (await session.execute(select(CadenceTemplate).where(CadenceTemplate.tenant_id == current_tenant_id())
                                  .order_by(CadenceTemplate.created_at))).scalars().all()
    return [await _cad_out(session, c) for c in rows]


@router.post("/cadences", status_code=201)
async def create_cadence(body: CadenceIn, user=Depends(M), session: AsyncSession = Depends(db)):
    _cad_check(body)
    c = CadenceTemplate(**body.model_dump())
    session.add(c)
    await session.flush()
    out = await _cad_out(session, c)
    await session.commit()
    return out


@router.put("/cadences/{cid}")
async def update_cadence(cid: uuid.UUID, body: CadenceIn, user=Depends(M), session: AsyncSession = Depends(db)):
    _cad_check(body)
    c = await _get(session, CadenceTemplate, cid, "کادنس")
    for k, v in body.model_dump().items():
        setattr(c, k, v)
    await session.flush()
    out = await _cad_out(session, c)
    await session.commit()
    return out


@router.delete("/cadences/{cid}", status_code=204)
async def delete_cadence(cid: uuid.UUID, user=Depends(M), session: AsyncSession = Depends(db)):
    c = await _get(session, CadenceTemplate, cid, "کادنس")
    for st in (await session.execute(select(Stage).where(Stage.cadence_template_id == c.id))).scalars():
        st.cadence_template_id = None
    await session.flush()
    await session.delete(c)
    await session.commit()


class StageCadenceIn(BaseModel):
    template_id: uuid.UUID | None = None


@router.put("/stages/{stage_id}/cadence")
async def set_stage_cadence(stage_id: uuid.UUID, body: StageCadenceIn, user=Depends(M),
                            session: AsyncSession = Depends(db)):
    st = await _get(session, Stage, stage_id, "مرحله")
    if body.template_id:
        await _get(session, CadenceTemplate, body.template_id, "کادنس")
    st.cadence_template_id = body.template_id
    await session.commit()
    return {"ok": True}


# ---------------------------------------------------------------- assignment

class AssignIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    order: int = 0
    active: bool = True
    entity: str = "deal"
    applies_on: str = "created"
    conditions: dict | None = None
    target_type: str = "team"
    target_id: uuid.UUID
    method: str = "round_robin"
    respect_attendance: bool = False
    max_open_per_user: int | None = Field(default=None, ge=1)
    fallback_user_id: uuid.UUID | None = None


def _assign_check(b: AssignIn):
    errs = []
    if b.entity not in ("deal", "case"):
        errs.append("نوع نامعتبر است")
    if b.applies_on not in APPLIES_ON:
        errs.append("زمان اجرا نامعتبر است")
    if b.method not in ASSIGN_METHODS:
        errs.append("روش نامعتبر است")
    if b.target_type not in ("team", "user"):
        errs.append("هدف نامعتبر است")
    if b.conditions:
        try:
            fe.compile_filter(b.conditions, b.entity)
        except Exception as e:                       # noqa: BLE001
            errs.append(f"شرط‌ها: {e}")
    if errs:
        raise HTTPException(422, detail={"code": "invalid_rule", "message": errs[0], "errors": errs})


def _as_out(r: AssignmentRule) -> dict:
    return {"id": str(r.id), "name": r.name, "order": r.order, "active": r.active, "entity": r.entity,
            "applies_on": r.applies_on, "conditions": r.conditions, "target_type": r.target_type,
            "target_id": str(r.target_id) if r.target_id else None, "method": r.method,
            "respect_attendance": r.respect_attendance, "max_open_per_user": r.max_open_per_user,
            "fallback_user_id": str(r.fallback_user_id) if r.fallback_user_id else None}


@router.get("/assignment/rules")
async def list_assignment(user=Depends(A), session: AsyncSession = Depends(db)):
    rows = (await session.execute(select(AssignmentRule).where(AssignmentRule.tenant_id == current_tenant_id())
                                  .order_by(AssignmentRule.order, AssignmentRule.created_at))).scalars().all()
    return [_as_out(r) for r in rows]


@router.post("/assignment/rules", status_code=201)
async def create_assignment(body: AssignIn, user=Depends(A), session: AsyncSession = Depends(db)):
    _assign_check(body)
    r = AssignmentRule(**body.model_dump())
    session.add(r)
    await session.flush()
    out = _as_out(r)
    await session.commit()
    return out


@router.put("/assignment/rules/{rid}")
async def update_assignment(rid: uuid.UUID, body: AssignIn, user=Depends(A), session: AsyncSession = Depends(db)):
    _assign_check(body)
    r = await _get(session, AssignmentRule, rid, "قانون")
    for k, v in body.model_dump().items():
        setattr(r, k, v)
    await session.flush()
    out = _as_out(r)
    await session.commit()
    return out


@router.delete("/assignment/rules/{rid}", status_code=204)
async def delete_assignment(rid: uuid.UUID, user=Depends(A), session: AsyncSession = Depends(db)):
    await session.delete(await _get(session, AssignmentRule, rid, "قانون"))
    await session.commit()


class ReorderIn(BaseModel):
    ids: list[uuid.UUID]


@router.post("/assignment/rules/reorder")
async def reorder_assignment(body: ReorderIn, user=Depends(A), session: AsyncSession = Depends(db)):
    for i, rid in enumerate(body.ids):
        r = await _get(session, AssignmentRule, rid, "قانون")
        r.order = i
    await session.commit()
    return {"ok": True}


@router.get("/assignment/rules/{rid}/preview")
async def preview_assignment(rid: uuid.UUID, n: int = 5, user=Depends(A), session: AsyncSession = Depends(db)):
    r = await _get(session, AssignmentRule, rid, "قانون")
    return await assignment.preview(session, r, min(max(n, 1), 20))


@router.get("/assignment/log")
async def assignment_log(page: int = 1, user=Depends(A), session: AsyncSession = Depends(db)):
    rows = (await session.execute(
        select(AssignmentLog, User.full_name).outerjoin(User, User.id == AssignmentLog.user_id)
        .where(AssignmentLog.tenant_id == current_tenant_id()).order_by(AssignmentLog.at.desc())
        .limit(50).offset((page - 1) * 50))).all()
    return [{"id": str(l.id), "rule_id": str(l.rule_id) if l.rule_id else None, "item_id": str(l.item_id),
             "user": n, "reason": l.reason, "at": l.at} for l, n in rows]
