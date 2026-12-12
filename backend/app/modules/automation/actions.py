"""Module 9.2 — the action catalog. Every action has `run(ctx, params)` (side effects, skipped when ctx.dry) and
a Persian one-line summary used by the visual builder and the dry run."""
from dataclasses import dataclass
from datetime import date, datetime, timedelta
import logging
import uuid
from collections.abc import Awaitable, Callable

from sqlalchemy import select

from app.core.base import utcnow
from app.core.events import emit
from app.modules.automation import assignment
from app.modules.automation.common import (ActionError, RetryableError, RunCtx, StopRun, TZ, add_offset, at_time,
                                           conditions_match, describe_offset, holidays_set, item_path, render_json,
                                           render_text)
from app.modules.identity.models import Team, User
from app.modules.identity.service import Conflict
from app.modules.pipelines import service as pipe_svc
from app.modules.pipelines.models import ItemLink, Pipeline, PipelineItem, Stage, Tag
from app.shared import jalali
from app.shared.notifications import notify

log = logging.getLogger(__name__)

Run = Callable[[RunCtx, dict], Awaitable[dict]]


@dataclass
class ActionDef:
    type: str
    label: str
    group: str
    params: list[dict]          # UI schema: {key, label, kind, required?, options?}
    run: Run


ACTIONS: dict[str, ActionDef] = {}


def action(type_: str, label: str, group: str, params: list[dict]):
    def deco(fn: Run):
        ACTIONS[type_] = ActionDef(type_, label, group, params, fn)
        return fn
    return deco


async def _name(session, Model, id_, attr="name"):
    if not id_:
        return "؟"
    o = await session.get(Model, uuid.UUID(str(id_)))
    return getattr(o, attr, None) or "؟" if o is not None else "؟"


# ---------------------------------------------------------------- owner resolution (shared with cadences)

async def resolve_owner(ctx: RunCtx, spec: dict | None, key_hint: str = "") -> uuid.UUID | None:
    spec = spec or {"rule": "item_owner"}
    rule = spec.get("rule", "item_owner")
    s = ctx.session
    if rule == "fixed_user":
        return uuid.UUID(str(spec["user_id"])) if spec.get("user_id") else None
    if rule == "round_robin_team":
        if not spec.get("team_id"):
            return None
        it = await ctx.item()
        return await assignment.pick_user(
            s, key=spec.get("key") or f"auto:{ctx.rule_id or key_hint}:{ctx.step}:{spec['team_id']}",
            team_id=uuid.UUID(str(spec["team_id"])), method=spec.get("method", "round_robin"),
            respect_attendance=bool(spec.get("respect_attendance")), max_open=spec.get("max_open_per_user"),
            kind=it.kind if it else "deal")
    it = await ctx.item()
    if rule == "item_owner" and it is not None and it.owner_id:
        return it.owner_id
    pid = await ctx.person_id()
    if pid:
        from app.modules.people.models import Person
        p = await s.get(Person, pid)
        if p is not None and getattr(p, "owner_id", None):
            return p.owner_id
    if ctx.payload.get("owner_id"):
        return uuid.UUID(str(ctx.payload["owner_id"]))
    return ctx.user.id if ctx.user else None


def _owner_text(spec):
    spec = spec or {}
    return {"fixed_user": "کاربر مشخص", "round_robin_team": "نوبتی بین اعضای تیم"}.get(spec.get("rule"), "مسئول مورد")


# ---------------------------------------------------------------- activities and items

@action("create_activity", "ساخت فعالیت", "فعالیت", [
    {"key": "type_id", "label": "نوع فعالیت", "kind": "activity_type", "required": True},
    {"key": "title", "label": "عنوان", "kind": "text"},
    {"key": "offset", "label": "چه زمانی", "kind": "offset"},
    {"key": "time_of_day", "label": "ساعت روز", "kind": "time"},
    {"key": "owner", "label": "مسئول", "kind": "owner_rule"},
    {"key": "requires_result", "label": "نیاز به توضیح", "kind": "bool"},
    {"key": "description", "label": "توضیح", "kind": "text"}])
async def create_activity(ctx: RunCtx, p: dict) -> dict:
    from app.modules.activities import service as act_svc
    s = ctx.session
    t = await act_svc.get_type(s, uuid.UUID(str(p["type_id"])))
    due = add_offset(ctx.now, p.get("offset"), await holidays_set(s))
    due = at_time(due, p.get("time_of_day"))
    local = due.astimezone(TZ)
    owner_id = await resolve_owner(ctx, p.get("owner"))
    if owner_id is None:
        raise ActionError("مسئول فعالیت مشخص نیست")
    it = await ctx.item()
    title = (await render_text(ctx, p.get("title"))) or t.name
    out = {"title": title, "due": jalali.format_jalali_datetime(due), "owner_id": str(owner_id)}
    if ctx.dry:
        return out
    a = await act_svc.create_activity(
        s, user=None, type_id=t.id, due_date=local.date(), title=title,
        due_time=None if p.get("no_time") else local.time().replace(second=0, microsecond=0), owner_id=owner_id,
        requires_result=bool(p.get("requires_result")), description=await render_text(ctx, p.get("description")) or None,
        item_id=it.id if it else None, person_id=await ctx.person_id(), source="automation")
    return {**out, "activity_id": str(a.id)}


@action("create_item", "ساخت معامله یا کارت", "معامله و کارت", [
    {"key": "pipeline_id", "label": "کاریز", "kind": "pipeline", "required": True},
    {"key": "stage_id", "label": "مرحله (اختیاری)", "kind": "stage"},
    {"key": "title", "label": "عنوان", "kind": "text"},
    {"key": "copy_amount", "label": "کپی مبلغ", "kind": "bool"},
    {"key": "owner", "label": "مسئول", "kind": "owner_rule"}])
async def create_item(ctx: RunCtx, p: dict) -> dict:
    s = ctx.session
    pl = await s.get(Pipeline, uuid.UUID(str(p["pipeline_id"])))
    if pl is None:
        raise ActionError("کاریز پیدا نشد")
    src = await ctx.item()
    title = (await render_text(ctx, p.get("title"))) or (src.title if src else "مورد جدید")
    owner_id = await resolve_owner(ctx, p.get("owner"))
    if ctx.dry:
        return {"kind": pl.kind, "title": title, "pipeline": pl.name}
    ext = f"auto:{ctx.rule_id}:{src.id if src else ctx.entity_id}" if p.get("once", True) and ctx.rule_id else None
    try:
        new, created = await pipe_svc.create_item(
            s, kind=pl.kind, title=title, pipeline_id=pl.id, stage_id=uuid.UUID(str(p["stage_id"])) if p.get("stage_id") else None,
            owner_id=owner_id, user=None, external_ref=ext, person_id=await ctx.person_id(),
            company_id=src.company_id if src else None,
            amount=src.amount if (src and p.get("copy_amount") and pl.kind == "deal") else None,
            tags=list(src.tags or []) if src else ())
    except Conflict as e:
        raise ActionError(str(e)) from e
    if created and src is not None and new.id != src.id:
        s.add(ItemLink(item_id=src.id, linked_item_id=new.id))
    return {"item_id": str(new.id), "created": created}


async def _item_or_stop(ctx: RunCtx) -> PipelineItem:
    it = await ctx.item()
    if it is None:
        raise StopRun("مورد پیدا نشد")
    return it


UPDATABLE = {"title": "عنوان", "owner_id": "مسئول", "priority": "اولویت", "expected_close_date": "تاریخ احتمالی بستن",
             "probability": "احتمال موفقیت", "description": "توضیحات", "amount": "مبلغ", "payment_status": "وضعیت پرداخت"}


@action("update_field", "تغییر فیلد", "معامله و کارت", [
    {"key": "field", "label": "فیلد", "kind": "item_field", "required": True},
    {"key": "value", "label": "مقدار", "kind": "text", "required": True}])
async def update_field(ctx: RunCtx, p: dict) -> dict:
    s = ctx.session
    it = await _item_or_stop(ctx)
    field, raw = p.get("field"), p.get("value")
    value = await render_json(ctx, raw)
    if field and field.startswith("custom."):
        from app.shared.custom_fields import defs_for
        d = next((d for d in await defs_for(s, it.kind) if d.key == field[7:]), None)
        if d is None:
            raise ActionError("فیلد اضافه پیدا نشد")
        data = {"custom": {**(it.custom or {}), str(d.id): value}}
    elif field in UPDATABLE:
        if field == "expected_close_date" and isinstance(value, str):
            value = date.fromisoformat(value) if "-" in value else (
                (await _today()) + timedelta(days=int(value or 0)))
        if field in ("probability", "amount") and value not in (None, ""):
            value = int(value)
        data = {field: value}
    else:
        raise ActionError("این فیلد قابل تغییر نیست")
    if ctx.dry:
        return {"field": field, "value": value}
    try:
        await pipe_svc.update_item(s, it, data, user=None)
    except Conflict as e:
        raise ActionError(str(e)) from e
    return {"field": field, "value": value}


async def _today():
    return jalali.tehran_today()


@action("add_tag", "افزودن برچسب", "معامله و کارت", [{"key": "tag", "label": "برچسب", "kind": "tag", "required": True}])
async def add_tag(ctx: RunCtx, p: dict) -> dict:
    return await _tag(ctx, p, add=True)


@action("remove_tag", "حذف برچسب", "معامله و کارت", [{"key": "tag", "label": "برچسب", "kind": "tag", "required": True}])
async def remove_tag(ctx: RunCtx, p: dict) -> dict:
    return await _tag(ctx, p, add=False)


async def _tag(ctx: RunCtx, p: dict, add: bool) -> dict:
    s = ctx.session
    it = await _item_or_stop(ctx)
    ref = p.get("tag")
    tag = None
    try:
        tag = await s.get(Tag, uuid.UUID(str(ref)))
    except ValueError:
        tag = (await s.execute(select(Tag).where(Tag.name == ref))).scalars().first()
    if tag is None:
        raise ActionError("برچسب پیدا نشد")
    have = list(it.tags or [])
    new = [*have, tag.id] if add and tag.id not in have else [t for t in have if t != tag.id] if not add else have
    if ctx.dry or new == have:
        return {"tag": tag.name, "changed": new != have}
    await pipe_svc.update_item(s, it, {"tags": new}, user=None)
    return {"tag": tag.name, "changed": True}


@action("move_stage", "جابه‌جایی مرحله یا کاریز", "معامله و کارت", [
    {"key": "stage_id", "label": "مرحله مقصد", "kind": "stage", "required": True}])
async def move_stage(ctx: RunCtx, p: dict) -> dict:
    it = await _item_or_stop(ctx)
    st = await ctx.session.get(Stage, uuid.UUID(str(p["stage_id"])))
    if st is None:
        raise ActionError("مرحله پیدا نشد")
    if ctx.dry:
        return {"stage": st.name}
    try:
        await pipe_svc.move_stage(ctx.session, it, st.id, user=None, actor_type="automation")
    except Conflict as e:
        raise ActionError(str(e)) from e
    return {"stage": st.name}


@action("assign_owner", "واگذاری مسئول", "معامله و کارت", [
    {"key": "owner", "label": "مسئول", "kind": "owner_rule", "required": True}])
async def assign_owner(ctx: RunCtx, p: dict) -> dict:
    it = await _item_or_stop(ctx)
    uid = await resolve_owner(ctx, p.get("owner") or {"rule": "fixed_user", "user_id": p.get("user_id")})
    if uid is None:
        raise ActionError("کسی برای واگذاری پیدا نشد")
    if ctx.dry:
        return {"owner_id": str(uid)}
    await assignment.set_owner(ctx.session, it, uid, None, reason="automation")
    return {"owner_id": str(uid)}


# ---------------------------------------------------------------- messages

async def _automation_batch(session, line):
    """Manual-batch mode (Module 7): automatic SMS wait in one review batch per day until someone presses «ارسال همه»."""
    from app.modules.sms.models import SmsBatch
    name = f"پیامک‌های خودکار {jalali.format_jalali_date(jalali.tehran_today())}"
    b = (await session.execute(select(SmsBatch).where(SmsBatch.name == name, SmsBatch.status == "draft")
                               .order_by(SmsBatch.created_at.desc()))).scalars().first()
    if b is None:
        b = SmsBatch(name=name, line_id=line.id if line else None, status="draft", marketing=False,
                     review_required=True, stop_on_error=True, report={"skipped": {}})
        session.add(b)
        await session.flush()
    return b


@action("send_sms", "ارسال پیامک", "پیام", [
    {"key": "template_id", "label": "قالب پیامک", "kind": "sms_template"},
    {"key": "body", "label": "یا متن دلخواه", "kind": "text"},
    {"key": "to", "label": "گیرنده", "kind": "enum", "options": ["person", "owner"]},
    {"key": "marketing", "label": "تبلیغاتی", "kind": "bool"},
    {"key": "mode", "label": "روش", "kind": "enum", "options": ["auto", "manual_batch"]}])
async def send_sms(ctx: RunCtx, p: dict) -> dict:
    from app.modules.sms import service as sms
    from app.modules.sms.models import SmsTemplate
    s = ctx.session
    tpl = await s.get(SmsTemplate, uuid.UUID(str(p["template_id"]))) if p.get("template_id") else None
    body_src = p.get("body") or (tpl.body if tpl else None)
    if not body_src:
        raise ActionError("متن یا قالب پیامک مشخص نیست")
    it = await ctx.item()
    pid = await ctx.person_id()
    to = p.get("to", "person")
    if to == "owner":
        uid = it.owner_id if it else (ctx.payload.get("owner_id"))
        u = await s.get(User, uuid.UUID(str(uid))) if uid else None
        number, person_id = (u.mobile if u else None), None
    else:
        number, person_id = (await sms.primary_mobile(s, pid) if pid else None), pid
    if not number:
        return {"skipped": "no_mobile"}
    marketing = bool(p.get("marketing", True)) and to == "person"
    lateness = ctx.now - (ctx.fire_at or ctx.now)
    if marketing and lateness > timedelta(hours=24):
        return {"skipped": "stale", "late_hours": round(lateness.total_seconds() / 3600, 1)}
    text = await render_text(ctx, body_src)
    out = {"to": number, "text": text, "mode": p.get("mode", "auto")}
    if ctx.dry:
        return out
    manual = p.get("mode") == "manual_batch"
    line = await sms.default_line(s)
    try:
        batch = await _automation_batch(s, line) if manual else None
        msg = await sms.enqueue(s, number=number, body=text, user=None, person_id=person_id,
                                item_id=it.id if it else None, template_id=tpl.id if tpl else None, batch=batch,
                                kind="automation", marketing=marketing, confirm_long=True,
                                status="pending_review" if manual else "queued")
        if batch is not None:
            batch.total = (await sms.batch_counts(s, batch.id))["total"]
    except sms.Skip as e:
        return {"skipped": e.reason}
    except Conflict as e:
        raise ActionError(str(e)) from e
    return {**out, "message_id": str(msg.id)}


@action("notify", "اعلان داخلی / تلگرام / بله", "پیام", [
    {"key": "to", "label": "به", "kind": "enum", "options": ["owner", "user", "team", "channel"]},
    {"key": "user_id", "label": "کاربر", "kind": "user"}, {"key": "team_id", "label": "تیم", "kind": "team"},
    {"key": "topic", "label": "کانال", "kind": "enum"},
    {"key": "channel", "label": "کانال ارسال", "kind": "enum", "options": ["inapp", "telegram", "bale", "all"]},
    {"key": "text", "label": "متن", "kind": "text", "required": True}])
async def notify_action(ctx: RunCtx, p: dict) -> dict:
    from app.modules.bots import service as bots
    s = ctx.session
    text = await render_text(ctx, p.get("text"))
    if not text:
        raise ActionError("متن اعلان خالی است")
    it = await ctx.item()
    to = p.get("to", "owner")
    if ctx.dry:
        return {"to": to, "text": text}
    if to == "channel":
        n = await bots.broadcast(s, p.get("topic") or "new_orders", text)
        return {"channels": n, "text": text}
    users: list[User] = []
    if to == "owner":
        uid = it.owner_id if it else ctx.payload.get("owner_id")
        if uid:
            users = [await s.get(User, uuid.UUID(str(uid)))]
    elif to == "user" and p.get("user_id"):
        users = [await s.get(User, uuid.UUID(str(p["user_id"])))]
    elif to == "team" and p.get("team_id"):
        users = [await s.get(User, uid) for uid, _ in await assignment.team_members(s, uuid.UUID(str(p["team_id"])))]
    users = [u for u in users if u is not None and u.is_active]
    channel = p.get("channel", "inapp")
    for u in users:
        await notify(s, u, "system", text[:300], link=item_path(it) if it else None, important=bool(p.get("important")))
        if channel in ("telegram", "bale", "all"):
            await bots.push_to_user(s, u, text, transports=None if channel == "all" else [channel])
    return {"users": len(users), "text": text}


@action("call_webhook", "فراخوانی وب‌هوک", "پیام", [
    {"key": "url", "label": "آدرس", "kind": "text", "required": True},
    {"key": "method", "label": "متد", "kind": "enum", "options": ["POST", "GET", "PUT"]},
    {"key": "body", "label": "بدنه JSON", "kind": "json"}])
async def call_webhook(ctx: RunCtx, p: dict) -> dict:
    from app.modules.sms import drivers, service as sms
    url = await render_text(ctx, p.get("url"))
    body = await render_json(ctx, p.get("body") or {})
    if ctx.dry:
        return {"url": url, "body": body}
    if not sms.safe_url(url):
        raise ActionError("این آدرس مجاز نیست (آدرس خصوصی یا نامعتبر)")
    try:
        code, _ = await sms.HTTP((p.get("method") or "POST").upper(), url, json=body, timeout=10)
    except drivers.NetworkError as e:
        raise RetryableError(str(e)[:150]) from e
    if code >= 500 or code == 429:
        raise RetryableError(f"پاسخ {code}")
    if code >= 400:
        raise ActionError(f"وب‌هوک پاسخ {code} داد")
    return {"status": code}


@action("wait", "صبر کن", "کنترل", [
    {"key": "amount", "label": "مقدار", "kind": "number"}, {"key": "unit", "label": "واحد", "kind": "enum",
                                                              "options": ["minutes", "hours", "days"]},
    {"key": "until", "label": "تا وقتی که شرط برقرار شود", "kind": "filter"},
    {"key": "timeout", "label": "حداکثر انتظار", "kind": "offset"}])
async def wait_action(ctx: RunCtx, p: dict) -> dict:     # executed by the engine (it needs to park the run)
    return {}


@action("stop_unless", "ادامه بده فقط اگر…", "کنترل", [
    {"key": "conditions", "label": "شرط", "kind": "filter", "required": True}])
async def stop_unless(ctx: RunCtx, p: dict) -> dict:
    ok = await conditions_match(ctx.session, p.get("conditions"), ctx.entity_key, ctx.entity_id)
    if not ok:
        raise StopRun("شرط ادامه برقرار نبود")
    return {"matched": True}


# ---------------------------------------------------------------- modules that arrive in later parts

def _later(name: str, event: str, label: str, params: list[dict], group: str):
    """Actions owned by a later module: they emit a request event the module subscribes to, so rules can be
    built today and start working the moment the module is installed."""
    async def run(ctx: RunCtx, p: dict) -> dict:
        pid = await ctx.person_id()
        it = await ctx.item()
        if ctx.dry:
            return {"event": event}
        emit(ctx.session, event, "people" if pid else "pipeline_items", pid or (it.id if it else None),
             {"action": name, "params": await render_json(ctx, p), "person_id": pid,
              "item_id": it.id if it else None})
        return {"requested": event}
    ACTIONS[name] = ActionDef(name, label, group, params, run)


_later("club_add_points", "club.automation_requested", "باشگاه: افزودن امتیاز",
       [{"key": "points", "label": "امتیاز", "kind": "number", "required": True},
        {"key": "reason", "label": "دلیل", "kind": "text"}], "باشگاه")
_later("club_issue_coupon", "club.automation_requested", "باشگاه: صدور کد تخفیف",
       [{"key": "percent", "label": "درصد", "kind": "number"}, {"key": "valid_days", "label": "اعتبار (روز)", "kind": "number"},
        {"key": "min_order", "label": "حداقل خرید", "kind": "number"}], "باشگاه")
_later("club_enroll", "club.automation_requested", "باشگاه: عضویت", [], "باشگاه")
_later("create_proforma", "proforma.automation_requested", "ساخت پیش‌فاکتور از قالب",
       [{"key": "template", "label": "قالب", "kind": "text"}], "مالی")
_later("send_survey", "survey.automation_requested", "ارسال نظرسنجی",
       [{"key": "survey_id", "label": "نظرسنجی", "kind": "text"}], "پیام")


# ---------------------------------------------------------------- Persian summaries

async def describe_action(session, a: dict) -> str:
    t = a.get("type")
    d = ACTIONS.get(t)
    if d is None:
        return "اقدام ناشناخته"
    if t == "create_activity":
        from app.modules.activities.models import ActivityType
        return (f"فعالیت «{a.get('title') or await _name(session, ActivityType, a.get('type_id'))}» را "
                f"{describe_offset(a.get('offset'))} برای {_owner_text(a.get('owner'))} بساز")
    if t == "create_item":
        return f"در کاریز «{await _name(session, Pipeline, a.get('pipeline_id'))}» مورد جدید بساز"
    if t == "update_field":
        return f"فیلد «{UPDATABLE.get(a.get('field'), a.get('field'))}» را روی «{a.get('value')}» بگذار"
    if t in ("add_tag", "remove_tag"):
        verb = "اضافه" if t == "add_tag" else "حذف"
        name = a.get("tag")
        try:
            name = await _name(session, Tag, uuid.UUID(str(name)))
        except ValueError:
            pass
        return f"برچسب «{name}» را {verb} کن"
    if t == "move_stage":
        return f"به مرحله «{await _name(session, Stage, a.get('stage_id'))}» ببر"
    if t == "assign_owner":
        return f"مسئول را {_owner_text(a.get('owner'))} کن"
    if t == "send_sms":
        from app.modules.sms.models import SmsTemplate
        what = await _name(session, SmsTemplate, a.get("template_id"), "title") if a.get("template_id") else "پیامک دلخواه"
        return (f"«{what}» را به {'مسئول' if a.get('to') == 'owner' else 'مشتری'} پیامک کن"
                f"{' (در دسته بازبینی)' if a.get('mode') == 'manual_batch' else ''}")
    if t == "notify":
        who = {"owner": "مسئول", "user": "یک کاربر", "team": "تیم", "channel": "کانال گروهی"}.get(a.get("to"), "مسئول")
        return f"به {who} اعلان بفرست: «{(a.get('text') or '')[:40]}»"
    if t == "call_webhook":
        return f"وب‌هوک {a.get('url', '')[:40]} را صدا بزن"
    if t == "wait":
        if a.get("until"):
            return "صبر کن تا شرط برقرار شود" + (f" (حداکثر {describe_offset(a.get('timeout'))})" if a.get("timeout") else "")
        return f"{jalali.fa_digits(a.get('amount') or 0)} {ACTION_UNITS.get(a.get('unit'), 'دقیقه')} صبر کن"
    if t == "stop_unless":
        return "فقط اگر شرط برقرار بود ادامه بده"
    return d.label


ACTION_UNITS = {"minutes": "دقیقه", "hours": "ساعت", "days": "روز"}


def validate_actions(actions: list) -> list[str]:
    errs = []
    if not isinstance(actions, list) or not actions:
        return ["دست‌کم یک اقدام لازم است"]
    for i, a in enumerate(actions, 1):
        d = ACTIONS.get(a.get("type") if isinstance(a, dict) else None)
        if d is None:
            errs.append(f"اقدام {jalali.fa_digits(i)}: نوع نامعتبر")
            continue
        for prm in d.params:
            if prm.get("required") and a.get(prm["key"]) in (None, "", []) and not (
                    d.type == "assign_owner" and a.get("user_id")):
                errs.append(f"اقدام {jalali.fa_digits(i)} ({d.label}): «{prm['label']}» را وارد کنید")
        if a["type"] == "wait" and not a.get("until") and not int(a.get("amount") or 0):
            errs.append(f"اقدام {jalali.fa_digits(i)}: مدت انتظار را وارد کنید")
    return errs
