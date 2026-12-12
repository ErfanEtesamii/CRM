"""Module 9.4 — stage cadences: entering a stage creates a chain of activities (and SMS) from the stage's template;
leaving the stage cancels the open ones. Idempotent per (item, stage, stage_entered_at)."""
from datetime import datetime
import logging
import uuid

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.core.base import new_id, utcnow
from app.core.context import Actor, current_tenant_id, set_actor
from app.core.events import subscribe
from app.modules.automation.actions import resolve_owner
from app.modules.automation.common import (RunCtx, TZ, add_offset, at_time, conditions_match, holidays_set,
                                           is_empty_filter, render_text)
from app.modules.automation.models import CadenceRun, CadenceSmsLink, CadenceTemplate
from app.modules.pipelines.models import PipelineItem, Stage

log = logging.getLogger(__name__)
UNITS = ("minutes", "hours", "days", "business_days", "weeks")


def validate_steps(steps) -> list[str]:
    errs = []
    if not isinstance(steps, list) or not steps:
        return ["دست‌کم یک گام لازم است"]
    for i, s in enumerate(steps, 1):
        if not s.get("activity_type_id"):
            errs.append(f"گام {i}: نوع فعالیت را انتخاب کنید")
        if (s.get("offset") or {}).get("unit", "minutes") not in UNITS:
            errs.append(f"گام {i}: واحد زمان نامعتبر است")
        if s.get("sms_mode") not in (None, "auto", "manual_batch"):
            errs.append(f"گام {i}: روش پیامک نامعتبر است")
    return errs


async def _cancel_sms(session, activity_ids: list):
    from app.modules.sms.models import SmsMessage
    if not activity_ids:
        return
    ids = (await session.execute(select(CadenceSmsLink.message_id).where(
        CadenceSmsLink.activity_id.in_(activity_ids)))).scalars().all()
    if ids:
        await session.execute(update(SmsMessage).where(
            SmsMessage.id.in_(ids), SmsMessage.status.in_(("queued", "pending_review", "draft")))
            .values(status="cancelled"))


async def cancel_open(session, item: PipelineItem, stage_id) -> int:
    """Stage exit with on_stage_exit=cancel_open: delete the not-yet-done cadence activities and queued SMS."""
    from app.modules.activities import service as act_svc
    from app.modules.activities.models import Activity
    n = 0
    for run in (await session.execute(select(CadenceRun).where(
            CadenceRun.item_id == item.id, CadenceRun.stage_id == stage_id, CadenceRun.status == "active"))).scalars():
        acts = (await session.execute(select(Activity).where(
            Activity.id.in_(run.created_activity_ids or []), Activity.done.is_(False),
            Activity.deleted_at.is_(None)))).scalars().all()
        await _cancel_sms(session, [a.id for a in acts])
        for a in acts:
            await act_svc.delete_activity(session, a, user=None)
            n += 1
        run.status, run.pending_steps = "cancelled", []
    return n


async def _materialize(session, item: PipelineItem, run: CadenceRun, tpl: CadenceTemplate, idx: int, step: dict,
                       base: datetime, holidays: set):
    """One step -> one activity (+ optional SMS linked to it)."""
    from app.modules.activities import service as act_svc
    from app.modules.activities.models import ActivityType
    if await session.get(ActivityType, uuid.UUID(str(step["activity_type_id"]))) is None:
        log.warning("cadence %s step %s: activity type is gone", tpl.id, idx)
        return None
    due = at_time(add_offset(base, step.get("offset"), holidays), step.get("time_of_day"))
    local = due.astimezone(TZ)
    ctx = RunCtx(session, entity_key=item.kind, entity_id=item.id, step=idx, now=base)
    owner_id = await resolve_owner(ctx, {**(step.get("owner") or {"rule": "item_owner"}),
                                         "key": f"cadence:{tpl.id}:{idx}"})
    if owner_id is None:
        return None
    title = (await render_text(ctx, step.get("title"))) or None
    a = await act_svc.create_activity(
        session, user=None, type_id=uuid.UUID(str(step["activity_type_id"])), due_date=local.date(), title=title,
        due_time=None if step.get("no_time") else local.time().replace(second=0, microsecond=0), owner_id=owner_id,
        requires_result=bool(step.get("requires_result")), item_id=item.id, person_id=item.person_id,
        source="cadence", cadence_run_id=run.id)
    run.created_activity_ids = [*(run.created_activity_ids or []), a.id]
    if step.get("sms_template_id"):
        await _queue_sms(session, ctx, item, run, a, step, due)
    return a


async def _queue_sms(session, ctx: RunCtx, item, run, activity, step: dict, due: datetime):
    from app.modules.automation.actions import _automation_batch
    from app.modules.sms import service as sms
    from app.modules.sms.models import SmsTemplate
    tpl = await session.get(SmsTemplate, uuid.UUID(str(step["sms_template_id"])))
    number = await sms.primary_mobile(session, item.person_id) if item.person_id and tpl else None
    if not number:
        return
    manual = step.get("sms_mode") == "manual_batch"
    text = await render_text(ctx, tpl.body)
    try:
        line = await sms.default_line(session)
        batch = await _automation_batch(session, line) if manual else None
        msg = await sms.enqueue(session, number=number, body=text, user=None, person_id=item.person_id,
                                item_id=item.id, template_id=tpl.id, batch=batch, kind="cadence", marketing=False,
                                confirm_long=True, status="pending_review" if manual else "queued",
                                scheduled_at=due if (not manual and due > utcnow()) else None)
        if batch is not None:
            batch.total = (await sms.batch_counts(session, batch.id))["total"]
    except sms.Skip:
        return
    session.add(CadenceSmsLink(message_id=msg.id, activity_id=activity.id, run_id=run.id,
                               auto_complete=step.get("auto_complete_when_sms_sent", True)))


async def start_cadence(session, item: PipelineItem, stage: Stage) -> CadenceRun | None:
    if stage.cadence_template_id is None or item.status != "open" or item.deleted_at is not None:
        return None
    tpl = await session.get(CadenceTemplate, stage.cadence_template_id)
    if tpl is None or not tpl.active:
        return None
    base = item.stage_entered_at or utcnow()
    key = f"{item.id}:{stage.id}:{base.isoformat()}"
    rid = (await session.execute(pg_insert(CadenceRun).values(
        id=new_id(), tenant_id=current_tenant_id(), item_id=item.id, stage_id=stage.id, template_id=tpl.id,
        dedupe_key=key, base_at=base, created_activity_ids=[], pending_steps=[], status="active", created_at=utcnow())
        .on_conflict_do_nothing(constraint="uq_cadence_runs_key").returning(CadenceRun.id))).scalar_one_or_none()
    if rid is None:
        return None                                            # this entry was already handled
    run = await session.get(CadenceRun, rid, populate_existing=True)
    holidays = await holidays_set(session)
    pending = []
    tok = set_actor(Actor(type="automation", name="کادنس"))
    try:
        for idx, step in enumerate(tpl.steps or []):
            cond = step.get("condition")
            if not is_empty_filter(cond) and not await conditions_match(session, cond, item.kind, item.id):
                if step.get("defer_until_condition"):
                    pending.append({"idx": idx, "step": step})
                continue
            await _materialize(session, item, run, tpl, idx, step, base, holidays)
    finally:
        tok.var.reset(tok)
    run.pending_steps = pending
    await session.flush()
    return run


async def process_item_pending(session, item_id, now: datetime | None = None) -> int:
    """Releases deferred steps whose condition has become true (for example: the tracking code was filled in)."""
    now = now or utcnow()
    n = 0
    runs = (await session.execute(select(CadenceRun).where(
        CadenceRun.item_id == item_id, CadenceRun.status == "active",
        func.jsonb_array_length(CadenceRun.pending_steps) > 0))).scalars().all()
    for run in runs:
        item = await session.get(PipelineItem, run.item_id)
        if item is None or item.status != "open" or item.deleted_at is not None or item.stage_id != run.stage_id:
            run.pending_steps = []
            continue
        tpl = await session.get(CadenceTemplate, run.template_id)
        holidays = await holidays_set(session)
        left = []
        tok = set_actor(Actor(type="automation", name="کادنس"))
        try:
            for p in run.pending_steps:
                if await conditions_match(session, p["step"].get("condition"), item.kind, item.id):
                    await _materialize(session, item, run, tpl, p["idx"], p["step"], now, holidays)
                    n += 1
                else:
                    left.append(p)
        finally:
            tok.var.reset(tok)
        run.pending_steps = left
    await session.flush()
    return n


async def process_pending(session, now: datetime | None = None) -> int:
    ids = (await session.execute(select(CadenceRun.item_id).where(
        CadenceRun.tenant_id == current_tenant_id(), CadenceRun.status == "active",
        func.jsonb_array_length(CadenceRun.pending_steps) > 0).distinct())).scalars().all()
    return sum([await process_item_pending(session, i, now) for i in ids])


# ---------------------------------------------------------------- events

async def _enter(session, item_id, stage_id, from_stage_id=None):
    item = await session.get(PipelineItem, item_id)
    if item is None or str(item.stage_id) != str(stage_id):    # the item already moved on; its own event handles it
        return
    if from_stage_id:
        old = await session.get(Stage, uuid.UUID(str(from_stage_id)))
        tpl = await session.get(CadenceTemplate, old.cadence_template_id) if old and old.cadence_template_id else None
        if tpl is not None and tpl.on_stage_exit == "cancel_open":
            await cancel_open(session, item, old.id)
    stage = await session.get(Stage, item.stage_id)
    if stage is not None:
        await start_cadence(session, item, stage)


@subscribe("deal.created", "case.created")
async def _on_created(session, evt):
    await _enter(session, evt.entity_id, (evt.payload or {}).get("stage_id"))


@subscribe("item.stage_changed")
async def _on_stage_changed(session, evt):
    p = evt.payload or {}
    await _enter(session, evt.entity_id, p.get("to_stage_id"), p.get("from_stage_id"))


@subscribe("deal.updated", "case.updated")
async def _on_updated(session, evt):
    await process_item_pending(session, evt.entity_id)


@subscribe("sms.sent")
async def _on_sms_sent(session, evt):
    """The cadence SMS went out: its activity is done (SPEC 9.4)."""
    from app.modules.activities import service as act_svc
    from app.modules.activities.models import Activity
    link = await session.get(CadenceSmsLink, evt.entity_id) if evt.entity_id else None
    if link is None or not link.auto_complete:
        return
    a = await session.get(Activity, link.activity_id)
    if a is not None and not a.done and a.deleted_at is None:
        await act_svc.complete(session, a, user=None, result="پیامک ارسال شد")
