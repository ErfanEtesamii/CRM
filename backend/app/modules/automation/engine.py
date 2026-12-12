"""Module 9.3 — the automation engine: trigger matching, conditions, loop guard, idempotent runs, execution with
waits and retries, the scheduler (resume + time-based triggers with watermarks) and the dry run."""
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
import json
import logging
import uuid
from collections.abc import Awaitable, Callable

from sqlalchemy import extract, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.core.base import new_id, utcnow
from app.core.context import Actor, current_tenant_id, set_actor, set_depth
from app.core.events import backoff, subscribe
from app.modules.automation.actions import ACTIONS, describe_action, validate_actions
from app.modules.automation.common import (ActionError, RetryableError, RunCtx, StopRun, TZ, conditions_match,
                                           describe_offset, is_empty_filter)
from app.modules.automation.models import AutomationRule, AutomationRun, AutomationWatermark
from app.modules.identity.models import User
from app.modules.identity.service import Conflict
from app.modules.pipelines.models import Pipeline, PipelineItem, Stage
from app.shared import filter_engine as fe
from app.shared import jalali
from app.shared.models import OutboxEvent
from app.shared.notifications import notify

log = logging.getLogger(__name__)
MAX_DEPTH = 5
MAX_ATTEMPTS = 5
CATCH_UP = timedelta(days=14)


def _safe(v):
    return json.loads(json.dumps(v, default=str))


# ---------------------------------------------------------------- trigger catalog

@dataclass
class TriggerDef:
    type: str
    label: str
    events: tuple[str, ...]
    params: list[dict]
    entity: Callable[[dict], str]            # entity the conditions are evaluated on


def _ent(t: dict, default="deal") -> str:
    return t.get("entity") or t.get("kind") or default


TRIGGERS: dict[str, TriggerDef] = {d.type: d for d in [
    TriggerDef("item_created", "ساخته شدن مورد جدید",
               ("deal.created", "case.created", "person.created", "company.created"),
               [{"key": "entity", "label": "نوع", "kind": "enum", "options": ["deal", "case", "person", "company"],
                 "required": True}, {"key": "pipeline_id", "label": "کاریز", "kind": "pipeline"}], _ent),
    TriggerDef("stage_changed", "تغییر مرحله", ("item.stage_changed",),
               [{"key": "kind", "label": "نوع", "kind": "enum", "options": ["deal", "case"]},
                {"key": "pipeline_id", "label": "کاریز", "kind": "pipeline"},
                {"key": "from_stage_id", "label": "از مرحله", "kind": "stage"},
                {"key": "to_stage_id", "label": "به مرحله", "kind": "stage"}], lambda t: _ent(t)),
    TriggerDef("field_changed", "تغییر یک فیلد", ("deal.updated", "case.updated", "person.updated"),
               [{"key": "entity", "label": "نوع", "kind": "enum", "options": ["deal", "case", "person"], "required": True},
                {"key": "field", "label": "فیلد", "kind": "text", "required": True},
                {"key": "from", "label": "از مقدار", "kind": "text"}, {"key": "to", "label": "به مقدار", "kind": "text"}], _ent),
    TriggerDef("deal_won", "موفق شدن معامله", ("deal.won",), [{"key": "pipeline_id", "label": "کاریز", "kind": "pipeline"}],
               lambda t: "deal"),
    TriggerDef("deal_lost", "ناموفق شدن معامله", ("deal.lost",),
               [{"key": "pipeline_id", "label": "کاریز", "kind": "pipeline"}, {"key": "reason_id", "label": "دلیل", "kind": "lost_reason"}],
               lambda t: "deal"),
    TriggerDef("deal_reopened", "بازگشایی معامله", ("deal.reopened",), [], lambda t: "deal"),
    TriggerDef("activity_completed", "انجام شدن فعالیت", ("activity.completed",),
               [{"key": "type_id", "label": "نوع فعالیت", "kind": "activity_type"},
                {"key": "outcome", "label": "نتیجه", "kind": "text"}], lambda t: "activity"),
    TriggerDef("activity_overdue", "عقب‌افتادن فعالیت", (),
               [{"key": "hours", "label": "چند ساعت بعد از موعد", "kind": "number", "required": True},
                {"key": "type_id", "label": "نوع فعالیت", "kind": "activity_type"}], lambda t: "activity"),
    TriggerDef("time_based", "رسیدن یک تاریخ", (),
               [{"key": "source", "label": "تاریخ مبنا", "kind": "time_source", "required": True},
                {"key": "value", "label": "چند", "kind": "number", "required": True},
                {"key": "unit", "label": "واحد", "kind": "enum", "options": ["minutes", "hours", "days", "weeks"]},
                {"key": "direction", "label": "قبل/بعد", "kind": "enum", "options": ["before", "after"]},
                {"key": "at", "label": "ساعت", "kind": "time"}], lambda t: TIME_SOURCES[t["source"]].entity if t.get("source") in TIME_SOURCES else "deal"),
    TriggerDef("sms_received", "دریافت پیامک", ("sms.received",),
               [{"key": "contains", "label": "متن شامل", "kind": "text"}], lambda t: "person"),
    TriggerDef("form_submitted", "ثبت فرم", ("form.submitted",), [{"key": "form_id", "label": "فرم", "kind": "text"}],
               lambda t: "person"),
    TriggerDef("survey_answered", "پاسخ نظرسنجی", ("survey.answered",), [], lambda t: "person"),
    TriggerDef("club_event", "رویداد باشگاه", ("club.joined", "club.tier_changed", "club.points_expiring"),
               [{"key": "event", "label": "رویداد", "kind": "enum",
                 "options": ["club.joined", "club.tier_changed", "club.points_expiring"], "required": True}], lambda t: "person"),
    TriggerDef("item_stagnant", "راکد شدن", ("item.became_stagnant",), [{"key": "kind", "label": "نوع", "kind": "enum", "options": ["deal", "case"]}],
               lambda t: _ent(t)),
    TriggerDef("item_rotten", "فاسد شدن", ("item.became_rotten",), [{"key": "kind", "label": "نوع", "kind": "enum", "options": ["deal", "case"]}],
               lambda t: _ent(t)),
]}
EVENT_MAP: dict[str, list[str]] = {}
for _d in TRIGGERS.values():
    for _e in _d.events:
        EVENT_MAP.setdefault(_e, []).append(_d.type)


def _match(trigger: dict, evt_type: str, p: dict) -> bool:
    t = trigger.get("type")
    s = lambda k: str(p.get(k)) if p.get(k) is not None else None      # noqa: E731
    if t == "item_created":
        return evt_type.split(".")[0] == trigger.get("entity") and (
            not trigger.get("pipeline_id") or str(trigger["pipeline_id"]) == s("pipeline_id"))
    if t == "stage_changed":
        return all(not trigger.get(k) or str(trigger[k]) == s(pk) for k, pk in (
            ("kind", "kind"), ("pipeline_id", "to_pipeline_id"), ("from_stage_id", "from_stage_id"),
            ("to_stage_id", "to_stage_id")))
    if t == "field_changed":
        if evt_type.split(".")[0] != trigger.get("entity"):
            return False
        ch = (p.get("changes") or {})
        f = trigger.get("field")
        if f not in ch and f not in (p.get("changed_fields") or []):
            return False
        c = ch.get(f) or {}
        return all(trigger.get(k) in (None, "") or str(c.get(k2)) == str(trigger[k]) for k, k2 in (("from", "from"), ("to", "to")))
    if t in ("deal_won", "deal_reopened"):
        return not trigger.get("pipeline_id") or str(trigger["pipeline_id"]) == s("pipeline_id")
    if t == "deal_lost":
        return (not trigger.get("pipeline_id") or str(trigger["pipeline_id"]) == s("pipeline_id")) and (
            not trigger.get("reason_id") or str(trigger["reason_id"]) == s("reason_id"))
    if t == "activity_completed":
        return (not trigger.get("type_id") or str(trigger["type_id"]) == s("type_id")) and (
            not trigger.get("outcome") or trigger["outcome"] == p.get("outcome"))
    if t == "sms_received":
        return not trigger.get("contains") or trigger["contains"] in (p.get("text") or "")
    if t == "form_submitted":
        return not trigger.get("form_id") or str(trigger["form_id"]) == s("form_id")
    if t == "club_event":
        return trigger.get("event") == evt_type
    if t in ("item_stagnant", "item_rotten"):
        return not trigger.get("kind") or trigger["kind"] == p.get("kind")
    return True


async def trigger_entity(session, evt: OutboxEvent) -> tuple[str | None, uuid.UUID | None]:
    """The record conditions and actions work on."""
    et, p = evt.entity_type, evt.payload or {}
    if et == "pipeline_items" and evt.entity_id:
        it = await session.get(PipelineItem, evt.entity_id)
        return (it.kind, it.id) if it is not None and it.deleted_at is None else (None, None)
    if et in ("person", "people"):
        return "person", evt.entity_id
    if et in ("company", "companies"):
        return "company", evt.entity_id
    if et == "activity":
        return "activity", evt.entity_id
    if p.get("person_id"):
        return "person", uuid.UUID(str(p["person_id"]))
    return None, None


# ---------------------------------------------------------------- creating runs

async def _insert_run(session, rule: AutomationRule, *, dedupe_key: str, entity_key, entity_id, payload: dict,
                      depth: int, fire_at: datetime, event_id=None, status="queued", log_=None):
    stmt = pg_insert(AutomationRun).values(
        id=new_id(), tenant_id=current_tenant_id(), rule_id=rule.id, rule_version=rule.version,
        trigger_event_id=event_id, dedupe_key=dedupe_key, entity_type=entity_key, entity_id=entity_id,
        status=status, current_step=0, depth=depth, attempts=0, actions_snapshot=_safe(rule.actions or []),
        run_as_user_id=rule.run_as_user_id, context=_safe(payload), log=_safe(log_ or []), fire_at=fire_at,
        started_at=utcnow(), finished_at=utcnow() if status in ("skipped",) else None,
    ).on_conflict_do_nothing(constraint="uq_automation_runs_rule_key").returning(AutomationRun.id)
    rid = (await session.execute(stmt)).scalar_one_or_none()
    return await session.get(AutomationRun, rid, populate_existing=True) if rid else None


async def _runs_so_far(session, rule_id, entity_id) -> int:
    return (await session.execute(select(func.count()).select_from(AutomationRun).where(
        AutomationRun.rule_id == rule_id, AutomationRun.entity_id == entity_id,
        AutomationRun.status.notin_(("skipped", "cancelled"))))).scalar_one()


async def start_run(session, rule: AutomationRule, *, dedupe_key, entity_key, entity_id, payload, depth, fire_at,
                    event_id=None, now=None):
    """Conditions, loop guard and idempotency, then execute. Returns the run or None."""
    if depth >= MAX_DEPTH:
        return await _insert_run(session, rule, dedupe_key=dedupe_key, entity_key=entity_key, entity_id=entity_id,
                                 payload=payload, depth=depth, fire_at=fire_at, event_id=event_id, status="skipped",
                                 log_=[{"skipped": "loop_guard", "depth": depth}])
    if not await conditions_match(session, rule.conditions, entity_key, entity_id):
        return None
    if rule.max_runs_per_item and entity_id and await _runs_so_far(session, rule.id, entity_id) >= rule.max_runs_per_item:
        return None
    run = await _insert_run(session, rule, dedupe_key=dedupe_key, entity_key=entity_key, entity_id=entity_id,
                            payload=payload, depth=depth, fire_at=fire_at, event_id=event_id)
    if run is not None:
        await execute(session, run, now=now)
    return run


@subscribe("*")
async def on_event(session, evt: OutboxEvent):
    """SPEC 9.3 on_event: called by the outbox dispatcher for every event."""
    types = EVENT_MAP.get(evt.type)
    if not types:
        return
    rules = (await session.execute(select(AutomationRule).where(
        AutomationRule.tenant_id == current_tenant_id(), AutomationRule.active.is_(True),
        AutomationRule.deleted_at.is_(None)))).scalars().all()
    rules = [r for r in rules if (r.trigger or {}).get("type") in types and _match(r.trigger, evt.type, evt.payload or {})]
    if not rules:
        return
    entity_key, entity_id = await trigger_entity(session, evt)
    if entity_key is None:
        return
    for rule in rules:
        try:
            async with session.begin_nested():
                await start_run(session, rule, dedupe_key=f"evt:{evt.id}:{entity_id}", entity_key=entity_key,
                                entity_id=entity_id, payload=evt.payload or {}, depth=evt.depth,
                                fire_at=evt.created_at or utcnow(), event_id=evt.id)
        except Exception:                                  # one broken rule never blocks the others
            log.exception("automation rule %s failed on %s", rule.id, evt.type)


# ---------------------------------------------------------------- execution

def _log(run: AutomationRun, **entry):
    run.log = [*(run.log or []), _safe({"at": utcnow().isoformat(), **entry})]


async def _notify_owner(session, rule: AutomationRule | None, run: AutomationRun, error: str):
    uid = (rule.created_by if rule else None)
    u = await session.get(User, uid) if uid else None
    if u is not None and u.is_active:
        await notify(session, u, "system", f"اتوماسیون «{rule.name}» با خطا مواجه شد", body=error[:300],
                     link=f"/settings/automation/{rule.id}")


async def _record_exists(session, run: AutomationRun) -> bool:
    if not run.entity_id or not run.entity_type:
        return True
    model = fe.REGISTRY[run.entity_type].model if run.entity_type in fe.REGISTRY else None
    if model is None:
        return True
    o = await session.get(model, run.entity_id)
    return o is not None and getattr(o, "deleted_at", None) is None


def _finish(run: AutomationRun, status: str, now: datetime):
    run.status, run.finished_at, run.resume_at, run.wait_state = status, now, None, None


async def execute(session, run: AutomationRun, *, now: datetime | None = None):
    now = now or utcnow()
    rule = await session.get(AutomationRule, run.rule_id)
    if not await _record_exists(session, run):
        _log(run, skipped="record_deleted")
        _finish(run, "cancelled", now)
        return run
    user = await session.get(User, run.run_as_user_id) if run.run_as_user_id else None
    ctx = RunCtx(session, rule_name=rule.name if rule else "", rule_id=run.rule_id, payload=run.context or {},
                 entity_key=run.entity_type, entity_id=run.entity_id, user=user, depth=run.depth, now=now,
                 fire_at=run.fire_at, run_id=run.id)
    atok = set_actor(Actor(type="automation", id=run.run_as_user_id, name=f"اتوماسیون: {rule.name if rule else ''}"))
    dtok = set_depth(run.depth + 1)
    try:
        run.status = "running"
        # a run that was waiting for a condition decides first whether to go on
        if run.wait_state:
            ws = run.wait_state
            met = await conditions_match(session, ws.get("until"), run.entity_type, run.entity_id) if ws.get("until") else True
            deadline = datetime.fromisoformat(ws["deadline"]) if ws.get("deadline") else None
            if not met:
                if deadline and now >= deadline:
                    _log(run, step=run.current_step - 1, timeout=True)
                    if ws.get("on_timeout") == "stop":
                        _finish(run, "done", now)
                        return run
                else:
                    run.status, run.resume_at = "waiting", now + timedelta(seconds=60)
                    if deadline:
                        run.resume_at = min(run.resume_at, deadline)
                    return run
            run.wait_state = None
        actions = run.actions_snapshot or []
        for i in range(run.current_step, len(actions)):
            a, ctx.step = actions[i], i
            if a.get("type") == "wait":
                await _park(run, a, i, now)
                return run
            d = ACTIONS.get(a.get("type"))
            if d is None:
                _log(run, step=i, type=a.get("type"), ok=False, error="unknown action")
                _finish(run, "failed", now)
                return run
            try:
                async with session.begin_nested():
                    out = await d.run(ctx, a)
                _log(run, step=i, type=a["type"], ok=True, output=out)
                run.current_step = i + 1
            except StopRun as e:
                _log(run, step=i, type=a["type"], ok=True, stopped=e.reason)
                _finish(run, "done", now)
                return run
            except RetryableError as e:
                run.attempts += 1
                _log(run, step=i, type=a["type"], ok=False, error=str(e), retry=run.attempts)
                if run.attempts >= MAX_ATTEMPTS:
                    _finish(run, "failed", now)
                    await _notify_owner(session, rule, run, f"{e}")
                else:
                    run.status, run.resume_at, run.current_step = "waiting", now + backoff(run.attempts), i
                return run
            except Exception as e:                              # noqa: BLE001 - permanent failure of this run only
                if not isinstance(e, (ActionError, Conflict)):
                    log.exception("automation action %s crashed", a.get("type"))
                _log(run, step=i, type=a["type"], ok=False, error=str(e)[:300])
                _finish(run, "failed", now)
                await _notify_owner(session, rule, run, str(e))
                return run
        _finish(run, "done", now)
        return run
    finally:
        dtok.var.reset(dtok)
        atok.var.reset(atok)
        await session.flush()


async def _park(run: AutomationRun, a: dict, i: int, now: datetime):
    run.current_step = i + 1
    if a.get("until"):
        timeout = a.get("timeout")
        deadline = None
        if timeout:
            from app.modules.automation.common import add_offset
            deadline = add_offset(now, timeout).isoformat()
        run.wait_state = {"until": a["until"], "deadline": deadline, "on_timeout": a.get("on_timeout", "continue")}
        run.resume_at = now + timedelta(seconds=60)
    else:
        unit = a.get("unit", "minutes")
        run.resume_at = now + timedelta(**{unit: int(a.get("amount") or 0)})
    run.status = "waiting"
    _log(run, step=i, type="wait", ok=True, resume_at=run.resume_at.isoformat())


async def resume_due(session, now: datetime | None = None) -> int:
    """Scheduler: continue waiting runs whose time has come. A disabled or deleted rule cancels them (SPEC 9.7)."""
    now = now or utcnow()
    runs = (await session.execute(select(AutomationRun).where(
        AutomationRun.tenant_id == current_tenant_id(), AutomationRun.status == "waiting",
        AutomationRun.resume_at <= now).order_by(AutomationRun.resume_at).limit(200)
        .with_for_update(skip_locked=True))).scalars().all()
    n = 0
    for run in runs:
        rule = await session.get(AutomationRule, run.rule_id)
        if rule is None or not rule.active or rule.deleted_at is not None:
            _log(run, skipped="rule_disabled")
            _finish(run, "cancelled", now)
            continue
        try:
            async with session.begin_nested():
                await execute(session, run, now=now)
            n += 1
        except Exception:
            log.exception("resume of run %s failed", run.id)
    return n


async def cancel_waiting(session, rule_id, reason: str):
    now = utcnow()
    for run in (await session.execute(select(AutomationRun).where(
            AutomationRun.rule_id == rule_id, AutomationRun.status.in_(("waiting", "queued"))))).scalars():
        _log(run, skipped=reason)
        _finish(run, "cancelled", now)


# ---------------------------------------------------------------- time-based triggers

@dataclass
class TimeSource:
    key: str
    label: str
    entity: str
    kind: str                     # date | datetime | annual
    rows: Callable[..., Awaitable[list[tuple]]]


async def _rows_deal_close(session, dates, **_):
    r = (await session.execute(select(PipelineItem.id, PipelineItem.expected_close_date).where(
        PipelineItem.tenant_id == current_tenant_id(), PipelineItem.kind == "deal", PipelineItem.status == "open",
        PipelineItem.deleted_at.is_(None), PipelineItem.expected_close_date.in_(dates)))).all()
    return [("deal", i, d, {}) for i, d in r]


async def _rows_birthday(session, dates, **_):
    from app.modules.people.models import Person
    md = {(d.month, d.day) for d in dates}
    out = []
    for pid, b in (await session.execute(select(Person.id, Person.birthday).where(
            Person.tenant_id == current_tenant_id(), Person.deleted_at.is_(None), Person.birthday.is_not(None),
            extract("month", Person.birthday).in_({m for m, _ in md})))).all():
        for d in dates:
            if (d.month, d.day) == (b.month, b.day):
                out.append(("person", pid, d, {}))
    return out


async def _rows_installment(session, dates, **_):
    from app.modules.billing.models import Payment
    out = []
    for p in (await session.execute(select(Payment).where(
            Payment.tenant_id == current_tenant_id(), Payment.due_date.in_(dates),
            Payment.status.in_(("scheduled", "overdue")), Payment.item_id.is_not(None)))).scalars():
        out.append(("deal", p.item_id, p.due_date, {"payment_id": str(p.id), "extra": {
            "installment.amount": jalali.fa_digits(f"{p.amount:,}"),
            "installment.due_date": jalali.format_jalali_date(p.due_date)}}))
    return out


def _dt_rows(model, col, entity, extra_where=()):
    async def rows(session, lo, hi, **_):
        c = getattr(model, col)
        q = select(model.id, c).where(model.tenant_id == current_tenant_id(), c > lo, c <= hi, *extra_where)
        return [(entity, i, v, {}) for i, v in (await session.execute(q)).all()]
    return rows


def _build_sources() -> dict[str, TimeSource]:
    from app.modules.people.models import CustomerStats
    P = PipelineItem
    srcs = [
        TimeSource("deal.expected_close_date", "تاریخ احتمالی بستن معامله", "deal", "date", _rows_deal_close),
        TimeSource("person.birthday", "تاریخ تولد شخص", "person", "annual", _rows_birthday),
        TimeSource("installment.due_date", "سررسید قسط", "deal", "date", _rows_installment),
        TimeSource("deal.stage_entered_at", "زمان ورود معامله به مرحله فعلی", "deal", "datetime",
                   _dt_rows(P, "stage_entered_at", "deal", (P.kind == "deal", P.status == "open", P.deleted_at.is_(None)))),
        TimeSource("deal.created_at", "زمان ثبت معامله", "deal", "datetime",
                   _dt_rows(P, "created_at", "deal", (P.kind == "deal", P.deleted_at.is_(None)))),
        TimeSource("person.last_purchase_at", "آخرین خرید شخص", "person", "datetime", _last_purchase_rows),
    ]
    return {s.key: s for s in srcs}


async def _last_purchase_rows(session, lo, hi, **_):
    from app.modules.people.models import CustomerStats
    q = select(CustomerStats.person_id, CustomerStats.last_purchase_at).where(
        CustomerStats.tenant_id == current_tenant_id(), CustomerStats.last_purchase_at > lo,
        CustomerStats.last_purchase_at <= hi)
    return [("person", i, v, {}) for i, v in (await session.execute(q)).all()]


class _Sources(dict):
    def __missing__(self, k):
        self.update(_build_sources())
        return dict.__getitem__(self, k)

    def __contains__(self, k):
        if not len(self):
            self.update(_build_sources())
        return dict.__contains__(self, k)

    def values(self):
        if not len(self):
            self.update(_build_sources())
        return dict.values(self)


TIME_SOURCES: dict[str, TimeSource] = _Sources()


def _offset_delta(t: dict) -> timedelta:
    v, unit = int(t.get("value") or 0), t.get("unit") or "days"
    return timedelta(**{unit: v})


async def _time_trigger_rows(session, rule: AutomationRule, lo: datetime, hi: datetime):
    """Records whose date + offset falls inside (lo, hi]. Returns [(entity, id, fire_at, key_part, extra)]."""
    t = rule.trigger
    src = TIME_SOURCES[t["source"]]
    sign = -1 if t.get("direction", "before") == "before" else 1       # fire = base + sign * offset
    delta = _offset_delta(t)
    out = []
    if src.kind in ("date", "annual"):
        hhmm = t.get("at") or "09:00"
        h, m = (int(x) for x in hhmm.split(":")[:2])
        days = timedelta(days=delta.days)
        d = lo.astimezone(TZ).date() - timedelta(days=1)
        end = hi.astimezone(TZ).date()
        fire_dates = []
        while d <= end:
            fire = datetime.combine(d, time(h, m), tzinfo=TZ).astimezone(timezone.utc)
            if lo < fire <= hi:
                fire_dates.append((d, fire))
            d += timedelta(days=1)
        if not fire_dates:
            return out
        base_for = {(fd - sign * days): fire for fd, fire in fire_dates}      # base = fire - sign*offset
        for ent, eid, base, extra in await src.rows(session, dates=list(base_for)):
            if src.kind == "annual":
                fire = next(f for bd, f in base_for.items() if (bd.month, bd.day) == (base.month, base.day)) \
                    if base in base_for else base_for.get(base)
                key = f"{fire.date().isoformat()}" if fire else base.isoformat()
                out.append((ent, eid, fire, f"{key}", extra))
            else:
                out.append((ent, eid, base_for[base], base.isoformat(), extra))
        return out
    # datetime sources: base in (lo - sign*delta, hi - sign*delta]
    for ent, eid, base, extra in await src.rows(session, lo=lo - sign * delta, hi=hi - sign * delta):
        out.append((ent, eid, base + sign * delta, base.isoformat(), extra))
    return out


async def ensure_watermark(session, rule_id, at: datetime | None = None):
    at = at or utcnow()
    await session.execute(pg_insert(AutomationWatermark).values(rule_id=rule_id, last_to=at).on_conflict_do_update(
        index_elements=["rule_id"], set_={"last_to": at}))


async def run_time_triggers(session, now: datetime | None = None) -> int:
    """SPEC 9.3 scheduler: evaluate each time-based rule over (watermark, now]. After downtime it catches up from
    the watermark (never more than 14 days back); duplicates are impossible because every fire has a dedupe key."""
    now = now or utcnow()
    rules = (await session.execute(select(AutomationRule).where(
        AutomationRule.tenant_id == current_tenant_id(), AutomationRule.active.is_(True),
        AutomationRule.deleted_at.is_(None)))).scalars().all()
    started = 0
    for rule in rules:
        ttype = (rule.trigger or {}).get("type")
        if ttype not in ("time_based", "activity_overdue"):
            continue
        wm = await session.get(AutomationWatermark, rule.id)
        if wm is None:
            await ensure_watermark(session, rule.id, now)       # first look: nothing from the past is replayed
            continue
        lo, hi = max(wm.last_to, now - CATCH_UP), now
        if hi <= lo:
            continue
        try:
            async with session.begin_nested():
                if ttype == "time_based":
                    for ent, eid, fire, key, extra in await _time_trigger_rows(session, rule, lo, hi):
                        r = await start_run(session, rule, dedupe_key=f"time:{rule.trigger['source']}:{eid}:{key}",
                                            entity_key=ent, entity_id=eid, payload=extra, depth=0, fire_at=fire, now=now)
                        started += r is not None
                else:
                    started += await _overdue_rows(session, rule, lo, hi, now)
                await ensure_watermark(session, rule.id, hi)
        except Exception:
            log.exception("time trigger of rule %s failed", rule.id)
    return started


async def _overdue_rows(session, rule: AutomationRule, lo, hi, now) -> int:
    from app.modules.activities.models import Activity
    off = timedelta(hours=int(rule.trigger.get("hours") or 0))
    q = select(Activity).where(
        Activity.tenant_id == current_tenant_id(), Activity.done.is_(False), Activity.deleted_at.is_(None),
        Activity.due_at > lo - off, Activity.due_at <= hi - off)
    if rule.trigger.get("type_id"):
        q = q.where(Activity.type_id == uuid.UUID(str(rule.trigger["type_id"])))
    n = 0
    for a in (await session.execute(q)).scalars().all():
        r = await start_run(session, rule, dedupe_key=f"overdue:{a.id}:{a.due_at.isoformat()}", entity_key="activity",
                            entity_id=a.id, payload={"owner_id": str(a.owner_id), "type_id": str(a.type_id)},
                            depth=0, fire_at=a.due_at + off, now=now)
        n += r is not None
    return n


async def tick(session, now: datetime | None = None) -> dict:
    """The every-minute job: resume waits, time triggers, pending cadence steps."""
    from app.modules.automation import cadence
    now = now or utcnow()
    return {"resumed": await resume_due(session, now), "timed": await run_time_triggers(session, now),
            "cadence": await cadence.process_pending(session, now)}


# ---------------------------------------------------------------- rules: validation, summaries, dry run

def validate_rule(data: dict) -> list[str]:
    errs = []
    t = data.get("trigger") or {}
    d = TRIGGERS.get(t.get("type"))
    if d is None:
        return ["رویداد شروع را انتخاب کنید"]
    for p in d.params:
        if p.get("required") and t.get(p["key"]) in (None, ""):
            errs.append(f"رویداد شروع: «{p['label']}» را وارد کنید")
    if t.get("type") == "time_based" and t.get("source") not in TIME_SOURCES:
        errs.append("تاریخ مبنا نامعتبر است")
    cond = data.get("conditions")
    if not is_empty_filter(cond):
        try:
            ent = d.entity(t)
            fe.compile_filter(cond, ent)
        except Exception as e:                                   # noqa: BLE001
            errs.append(f"شرط‌ها: {e}")
    errs += validate_actions(data.get("actions") or [])
    return errs


async def describe_trigger(session, t: dict) -> str:
    ty = t.get("type")
    d = TRIGGERS.get(ty)
    if d is None:
        return "رویداد نامشخص"
    ent = {"deal": "معامله", "case": "کارت", "person": "شخص", "company": "شرکت"}
    if ty == "item_created":
        return f"وقتی {ent.get(t.get('entity'), 'مورد')} جدید ساخته شد"
    if ty == "stage_changed":
        extra = ""
        if t.get("to_stage_id"):
            st = await session.get(Stage, uuid.UUID(str(t["to_stage_id"])))
            extra = f" به مرحله «{st.name if st else '؟'}»"
        return f"وقتی مورد{extra} رفت"
    if ty == "field_changed":
        return f"وقتی فیلد «{t.get('field')}» تغییر کرد"
    if ty == "activity_overdue":
        return f"وقتی فعالیتی {jalali.fa_digits(t.get('hours') or 0)} ساعت از موعدش گذشت"
    if ty == "time_based":
        src = TIME_SOURCES[t["source"]].label if t.get("source") in TIME_SOURCES else "تاریخ"
        word = "پیش از" if t.get("direction", "before") == "before" else "پس از"
        return f"{describe_offset({'value': t.get('value'), 'unit': t.get('unit', 'days')}).replace(' بعد', '').replace(' قبل', '')} {word} «{src}»"
    if ty == "club_event":
        return {"club.joined": "وقتی عضو باشگاه شد", "club.tier_changed": "وقتی سطح باشگاه عوض شد",
                "club.points_expiring": "وقتی امتیازها رو به انقضا بود"}.get(t.get("event"), d.label)
    return f"وقتی {d.label} رخ داد"


async def describe_rule(session, rule: AutomationRule | dict) -> str:
    g = (lambda k: rule.get(k)) if isinstance(rule, dict) else (lambda k: getattr(rule, k))
    parts = [await describe_trigger(session, g("trigger") or {})]
    if not is_empty_filter(g("conditions")):
        parts.append("و شرط‌ها برقرار بود")
    acts = [await describe_action(session, a) for a in (g("actions") or [])]
    return "، ".join(parts) + ": " + "، سپس ".join(acts)


async def dry_run(session, rule: dict, entity_key: str, entity_id, user=None) -> dict:
    """«Test on a record» (SPEC 9.6): which conditions match and what every action would do — nothing is saved."""
    sp = await session.begin_nested()
    try:
        matches = await conditions_match(session, rule.get("conditions"), entity_key, entity_id)
        ctx = RunCtx(session, rule_name=rule.get("name") or "", rule_id=None, payload={}, entity_key=entity_key,
                     entity_id=entity_id, user=user, dry=True)
        it = await ctx.item()
        if it is not None and it.owner_id:
            ctx.payload = {"owner_id": str(it.owner_id)}
        steps = []
        for i, a in enumerate(rule.get("actions") or []):
            ctx.step = i
            step = {"index": i, "type": a.get("type"), "summary": await describe_action(session, a)}
            d = ACTIONS.get(a.get("type"))
            if d is None:
                step["error"] = "اقدام ناشناخته"
            elif a["type"] == "wait":
                step["detail"] = {"note": "اجرا اینجا متوقف و بعداً ادامه پیدا می‌کند"}
            else:
                try:
                    step["detail"] = _safe(await d.run(ctx, a))
                except StopRun as e:
                    step["detail"] = {"stops": e.reason}
                except Exception as e:                           # noqa: BLE001
                    step["error"] = str(e)[:200]
            steps.append(step)
        return {"conditions_match": matches, "steps": steps,
                "summary": await describe_rule(session, rule)}
    finally:
        await sp.rollback()
