"""Module 5 services: activities (create, edit, complete, postpone, delete), Jalali-aware
recurrence, reminders, the overdue / stagnant / rotten / health-score algorithms
(SPEC 5.3-5.6), the periodic follow-up wiring (Module 3) and notes/comments."""
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
import re
import uuid
from zoneinfo import ZoneInfo

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.base import utcnow
from app.core.context import current_actor, current_tenant_id
from app.core.events import emit, subscribe
from app.core.visibility import can
from app.modules.activities.models import Activity, ActivityReminder, ActivityType, CHANNELS, Comment, Note, OUTCOMES
from app.modules.identity.service import Conflict
from app.modules.people import service as people_svc
from app.modules.people.models import FollowupRule
from app.modules.pipelines import service as pipe_svc
from app.modules.pipelines.models import Pipeline, PipelineItem, Stage
from app.shared import jalali
from app.shared.notifications import notify

TEHRAN = ZoneInfo("Asia/Tehran")
NO_TIME_HOUR = 9            # SPEC 5.3: activities without time use 09:00 Tehran for reminder math
CHRONIC_POSTPONES = 3


class Validation(Conflict):
    pass


class Forbidden(Conflict):
    status = 403


# ---------------- time helpers ----------------

def local_now(now: datetime | None = None) -> datetime:
    return (now or utcnow()).astimezone(TEHRAN)


def due_at_of(d: date, t: time | None) -> datetime:
    t = t or time(NO_TIME_HOUR, 0)
    return datetime.combine(d, t, tzinfo=TEHRAN).astimezone(ZoneInfo("UTC"))


def is_overdue(a, now: datetime | None = None) -> bool:
    """SPEC 5.4. Activities without a time are never overdue on their own day."""
    if a.done:
        return False
    ln = local_now(now)
    today = ln.date()
    if a.due_date < today:
        return True
    return a.due_date == today and a.due_time is not None and a.due_time < ln.time().replace(tzinfo=None)


def flags(item, stage, pipe, now: datetime) -> tuple[bool, bool]:
    """SPEC 5.5, exactly: strictly more than N whole days."""
    stagnant = bool(stage is not None and stage.stagnant_days is not None and item.stage_entered_at is not None
                    and (now - item.stage_entered_at).days > stage.stagnant_days)
    limit = stage.rotten_days if (stage is not None and stage.rotten_days is not None) else (
        pipe.global_rotten_days if pipe is not None else None)
    last_touch = item.last_activity_done_at or item.created_at or now
    rotten = limit is not None and (now - last_touch).days > limit
    return stagnant, rotten


def health_score(has_next: bool, has_overdue: bool, stagnant: bool, rotten: bool) -> int:
    score = 100 - (0 if has_next else 30) - (25 if has_overdue else 0) - (20 if stagnant else 0) - (25 if rotten else 0)
    return max(score, 0)


def health_color(score: int | None) -> str | None:
    if score is None:
        return None
    return "green" if score >= 70 else "amber" if score >= 40 else "red"


# ---------------- recurrence (Jalali-aware subset of RRULE) ----------------

DAYS = {"SA": 5, "SU": 6, "MO": 0, "TU": 1, "WE": 2, "TH": 3, "FR": 4}


@dataclass
class Rule:
    freq: str                    # DAILY | WEEKLY | MONTHLY
    interval: int = 1
    byday: tuple[int, ...] = ()
    bymonthday: int | None = None   # Jalali day of month
    until: date | None = None
    count: int | None = None


def parse_rule(s: str | None) -> Rule | None:
    if not s:
        return None
    parts = dict(p.split("=", 1) for p in s.upper().split(";") if "=" in p)
    freq = parts.get("FREQ")
    if freq not in ("DAILY", "WEEKLY", "MONTHLY"):
        raise Validation("قانون تکرار معتبر نیست")
    try:
        r = Rule(freq=freq, interval=max(int(parts.get("INTERVAL", 1)), 1))
        if "BYDAY" in parts:
            r.byday = tuple(sorted({DAYS[d] for d in parts["BYDAY"].split(",") if d}))
        if "BYMONTHDAY" in parts:
            r.bymonthday = int(parts["BYMONTHDAY"])
            if not 1 <= r.bymonthday <= 31:
                raise ValueError
        if "UNTIL" in parts:
            r.until = date.fromisoformat(parts["UNTIL"][:10])
        if "COUNT" in parts:
            r.count = max(int(parts["COUNT"]), 1)
    except (ValueError, KeyError):
        raise Validation("قانون تکرار معتبر نیست")
    return r


def next_date(rule: Rule, current: date, anchor: date) -> date:
    """The occurrence after `current`. `anchor` is the first occurrence of the series."""
    if rule.freq == "DAILY":
        return current + timedelta(days=rule.interval)
    if rule.freq == "WEEKLY":
        days = rule.byday or (current.weekday(),)
        base = jalali.week_start(anchor)
        d = current + timedelta(days=1)
        for _ in range(7 * rule.interval + 7):
            weeks = (jalali.week_start(d) - base).days // 7
            if d.weekday() in days and weeks % rule.interval == 0:
                return d
            d += timedelta(days=1)
        raise Validation("قانون تکرار معتبر نیست")
    # MONTHLY on Jalali day N; short months clamp (31 Shahrivar -> 30 Mehr, 30 Esfand -> 29/30)
    day = rule.bymonthday or jalali.to_jalali(anchor).day
    j = jalali.to_jalali(current)
    total = j.year * 12 + (j.month - 1) + rule.interval
    y, m = divmod(total, 12)
    m += 1
    return jalali.from_jalali(y, m, min(day, jalali.month_length(y, m)))


def describe_rule(s: str | None) -> str | None:
    r = parse_rule(s) if s else None
    if r is None:
        return None
    names = {5: "شنبه", 6: "یکشنبه", 0: "دوشنبه", 1: "سه‌شنبه", 2: "چهارشنبه", 3: "پنجشنبه", 4: "جمعه"}
    if r.freq == "DAILY":
        txt = "هر روز" if r.interval == 1 else f"هر {jalali.fa_digits(r.interval)} روز"
    elif r.freq == "WEEKLY":
        days = "، ".join(names[d] for d in sorted(r.byday, key=lambda x: (x - 5) % 7)) if r.byday else ""
        txt = ("هر هفته" if r.interval == 1 else f"هر {jalali.fa_digits(r.interval)} هفته") + (f" ({days})" if days else "")
    else:
        txt = ("هر ماه" if r.interval == 1 else f"هر {jalali.fa_digits(r.interval)} ماه") + (
            f" روز {jalali.fa_digits(r.bymonthday)}" if r.bymonthday else "")
    if r.until:
        txt += f" تا {jalali.format_jalali_date(r.until)}"
    if r.count:
        txt += f"، {jalali.fa_digits(r.count)} بار"
    return txt


# ---------------- access ----------------

def _uid(user):
    return user.id if user is not None else None


def can_edit(user, a: Activity) -> bool:
    if user is None:
        return True
    return a.owner_id == user.id or a.created_by == user.id or can(user, "activities.manage")


def require_edit(user, a: Activity):
    if not can_edit(user, a):
        raise Forbidden("اجازه ویرایش این فعالیت را ندارید")


# ---------------- linked items and health ----------------

def item_ids_of(a: Activity) -> list[uuid.UUID]:
    out = [a.item_id] if a.item_id else []
    out += [i for i in (a.extra_item_ids or []) if i not in out]
    return out


def _for_item(item_id):
    return or_(Activity.item_id == item_id, Activity.extra_item_ids.contains([item_id]))


def _alive():
    return Activity.deleted_at.is_(None)


async def planned_for_item(session, item_id) -> list[Activity]:
    return (await session.execute(select(Activity).where(_for_item(item_id), _alive(), Activity.done.is_(False))
                                  .order_by(Activity.due_at))).scalars().all()


@pipe_svc.register_health_provider
async def _health(session, item: PipelineItem, now: datetime):
    """SPEC 5.6. Closed items keep last_activity_done_at but carry no warnings or score."""
    planned = await planned_for_item(session, item.id)
    last_done = (await session.execute(select(func.max(Activity.done_at)).where(
        _for_item(item.id), _alive(), Activity.done.is_(True)))).scalar()
    item.last_activity_done_at = last_done
    item.next_activity_at = planned[0].due_at if planned else None
    if item.status != "open" or item.deleted_at is not None:
        item.has_next_activity = bool(planned)
        item.has_overdue = False
        item.is_stagnant = item.is_rotten = False
        item.health_score = None
        return
    item.has_next_activity = bool(planned)
    item.has_overdue = any(is_overdue(a, now) for a in planned)
    stage = await session.get(Stage, item.stage_id)
    pipe = await session.get(Pipeline, item.pipeline_id)
    was_stagnant, was_rotten = item.is_stagnant, item.is_rotten
    item.is_stagnant, item.is_rotten = flags(item, stage, pipe, now)
    if item.id is not None:           # Module 9 triggers: «became stagnant / rotten»
        if item.is_stagnant and not was_stagnant:
            emit(session, "item.became_stagnant", "pipeline_items", item.id, {"kind": item.kind})
        if item.is_rotten and not was_rotten:
            emit(session, "item.became_rotten", "pipeline_items", item.id, {"kind": item.kind})
    item.health_score = health_score(item.has_next_activity, item.has_overdue, item.is_stagnant, item.is_rotten)


async def recompute_items(session, ids) -> list[PipelineItem]:
    out = []
    for iid in {i for i in ids if i}:
        it = await session.get(PipelineItem, iid)
        if it is not None:
            await pipe_svc.recompute_health(session, it)
            out.append(it)
    return out


@pipe_svc.register_open_activities
async def _open_for_won(session, item):
    return [{"id": str(a.id), "title": a.title, "due_date": a.due_date.isoformat()}
            for a in await planned_for_item(session, item.id)]


@pipe_svc.register_close_activities
async def _close_for_won(session, item, action):
    """Won with planned activities: «cancel» soft-deletes them, «keep» leaves them."""
    if action != "cancel":
        return
    for a in await planned_for_item(session, item.id):
        a.deleted_at = utcnow()
        emit(session, "activity.deleted", "activity", a.id, {"reason": "item_won", "item_id": str(item.id)})


# ---------------- create / update ----------------

async def get_type(session, type_id) -> ActivityType:
    t = await session.get(ActivityType, type_id) if type_id else None
    if t is None or t.tenant_id != current_tenant_id():
        raise Validation("نوع فعالیت را انتخاب کنید")
    return t


async def _check_links(session, data: dict):
    from app.modules.people.models import Company, Person
    for key, Model in (("person_id", Person), ("company_id", Company), ("item_id", PipelineItem)):
        v = data.get(key)
        if v and (await session.get(Model, v)) is None:
            raise Validation("رکورد مرتبط پیدا نشد")
    for v in data.get("extra_item_ids") or []:
        if (await session.get(PipelineItem, v)) is None:
            raise Validation("رکورد مرتبط پیدا نشد")


FIELDS = {"type_id", "title", "description", "due_date", "due_time", "duration_min", "owner_id", "requires_result", "result",
          "person_id", "company_id", "item_id", "extra_item_ids", "recurrence_rule"}


async def create_activity(session: AsyncSession, *, user=None, type_id, due_date: date, title: str | None = None,
                          due_time: time | None = None, duration_min: int | None = None, owner_id=None,
                          done: bool = False, result: str | None = None, outcome: str | None = None,
                          reminders: list[dict] | None = None, mentions: list | None = None,
                          source: str = "user", **fields) -> Activity:
    t = await get_type(session, type_id)
    owner_id = owner_id or _uid(user)
    if owner_id is None:
        raise Validation("مسئول فعالیت را انتخاب کنید")
    if fields.get("recurrence_rule"):
        parse_rule(fields["recurrence_rule"])
    await _check_links(session, fields)
    extra = [uuid.UUID(str(i)) for i in (fields.pop("extra_item_ids", None) or [])]
    a = Activity(type_id=t.id, title=(title or "").strip() or t.name, due_date=due_date, due_time=due_time,
                 due_at=due_at_of(due_date, due_time),
                 duration_min=t.default_duration_min if duration_min is None else duration_min,
                 owner_id=owner_id, created_by=_uid(user), source=source, series_date=due_date,
                 extra_item_ids=[i for i in extra if i != fields.get("item_id")], **fields)
    session.add(a)
    await session.flush()
    if a.recurrence_rule:
        a.recurrence_parent_id = a.id
    for r in reminders or []:
        await add_reminder(session, a, int(r.get("offset_min", 15)), r.get("channel", "inapp"))
    emit(session, "activity.created", "activity", a.id, _payload(a))
    if user is not None and owner_id != user.id:
        from app.modules.identity.models import User
        owner = await session.get(User, owner_id)
        if owner is not None:
            await notify(session, owner, "assigned_to_me", f"فعالیت «{a.title}» به شما واگذار شد",
                         link=f"/activities?open={a.id}")
    await notify_mentions(session, user, mentions, f"در فعالیت «{a.title}» از شما نام برده شد",
                          f"/activities?open={a.id}")
    if done:
        await complete(session, a, user, result=result, outcome=outcome)
    else:
        await recompute_items(session, item_ids_of(a))
    return a


def _payload(a: Activity) -> dict:
    return {"type_id": str(a.type_id), "owner_id": str(a.owner_id), "person_id": str(a.person_id or ""),
            "company_id": str(a.company_id or ""), "item_ids": [str(i) for i in item_ids_of(a)],
            "due_at": a.due_at.isoformat(), "source": a.source}


async def add_reminder(session, a: Activity, offset_min: int, channel: str = "inapp") -> ActivityReminder:
    if channel not in CHANNELS:
        raise Validation("کانال یادآور معتبر نیست")
    r = ActivityReminder(activity_id=a.id, offset_min=max(offset_min, 0), channel=channel)
    session.add(r)
    return r


async def set_reminders(session, a: Activity, reminders: list[dict]):
    old = (await session.execute(select(ActivityReminder).where(ActivityReminder.activity_id == a.id))).scalars().all()
    for r in old:
        await session.delete(r)
    for r in reminders:
        await add_reminder(session, a, int(r.get("offset_min", 15)), r.get("channel", "inapp"))


async def update_activity(session: AsyncSession, a: Activity, data: dict, user=None, scope: str = "this") -> Activity:
    """scope «this» edits only this occurrence; «following» also changes the series
    template (rule, time, title...) that the next occurrences are cloned from."""
    require_edit(user, a)
    if a.deleted_at is not None:
        raise Validation("این فعالیت حذف شده است")
    data = {k: v for k, v in data.items() if k in FIELDS}
    if "type_id" in data:
        await get_type(session, data["type_id"])
    if data.get("recurrence_rule"):
        parse_rule(data["recurrence_rule"])
    await _check_links(session, data)
    before_items = item_ids_of(a)
    old_owner = a.owner_id
    if "extra_item_ids" in data:
        data["extra_item_ids"] = [uuid.UUID(str(i)) for i in data["extra_item_ids"] or []]
    if "title" in data:
        data["title"] = (data["title"] or "").strip() or a.title
    for k, v in data.items():
        setattr(a, k, v)
    if "due_date" in data or "due_time" in data:
        a.due_at = due_at_of(a.due_date, a.due_time)
        if scope == "following" or not a.recurrence_rule:
            a.series_date = a.due_date
    if a.recurrence_rule and a.recurrence_parent_id is None:
        a.recurrence_parent_id = a.id
    if scope == "following" and a.recurrence_parent_id and a.recurrence_parent_id != a.id:
        # this occurrence becomes the new template of the rest of the series
        a.recurrence_parent_id = a.id
        a.recurrence_index = 1
    if scope == "this" and a.recurrence_rule and a.recurrence_parent_id == a.id and {"title", "due_time"} & data.keys():
        pass   # first occurrence is its own template: «this» on it is the same as «following»
    if a.owner_id != old_owner and user is not None and a.owner_id != user.id:
        from app.modules.identity.models import User
        owner = await session.get(User, a.owner_id)
        if owner is not None:
            await notify(session, owner, "assigned_to_me", f"فعالیت «{a.title}» به شما واگذار شد",
                         link=f"/activities?open={a.id}")
    emit(session, "activity.updated", "activity", a.id, _payload(a))
    await session.flush()
    await recompute_items(session, before_items + item_ids_of(a))
    return a


async def reschedule(session, a: Activity, due_date: date, due_time: time | None = ..., user=None,
                     duration_min: int | None = None) -> Activity:
    """Calendar drag / resize."""
    data = {"due_date": due_date}
    if due_time is not ...:
        data["due_time"] = due_time
    if duration_min is not None:
        data["duration_min"] = max(int(duration_min), 0)
    return await update_activity(session, a, data, user)


POSTPONE = {"1h": timedelta(hours=1), "3h": timedelta(hours=3), "1d": timedelta(days=1), "2d": timedelta(days=2),
            "1w": timedelta(days=7)}


async def postpone(session, a: Activity, amount: str, user=None) -> Activity:
    """SPEC 5.3: shifts date/time, counts the postpones, audit comes from the model hook."""
    require_edit(user, a)
    if a.done:
        raise Validation("فعالیت انجام‌شده را نمی‌توان به تعویق انداخت")
    delta = POSTPONE.get(amount)
    if delta is None:
        raise Validation("مقدار تعویق معتبر نیست")
    if delta < timedelta(days=1):
        if a.due_time is None:
            # no time: hours make no sense, move to the next day
            a.due_date = a.due_date + timedelta(days=1)
        else:
            base = datetime.combine(a.due_date, a.due_time) + delta
            a.due_date, a.due_time = base.date(), base.time()
    else:
        a.due_date = a.due_date + delta
    a.due_at = due_at_of(a.due_date, a.due_time)
    a.postponed_count = (a.postponed_count or 0) + 1
    # unsent reminders fire again relative to the new time; sent ones are re-armed
    for r in (await session.execute(select(ActivityReminder).where(ActivityReminder.activity_id == a.id))).scalars():
        r.sent_at = None
    emit(session, "activity.postponed", "activity", a.id, {**_payload(a), "count": a.postponed_count})
    await session.flush()
    await recompute_items(session, item_ids_of(a))
    return a


async def delete_activity(session, a: Activity, user=None, scope: str = "this") -> list[PipelineItem]:
    """Soft delete. Returns the open linked items that are left without a next activity
    (SPEC 5.7: the warning is raised immediately). scope «following» also stops the series."""
    require_edit(user, a)
    a.deleted_at = utcnow()
    if scope == "following":
        a.recurrence_rule = None
    emit(session, "activity.deleted", "activity", a.id, _payload(a))
    await session.flush()
    items = await recompute_items(session, item_ids_of(a))
    return [i for i in items if i.status == "open" and not i.has_next_activity]


async def complete(session: AsyncSession, a: Activity, user=None, result: str | None = None,
                   outcome: str | None = None, now: datetime | None = None) -> dict:
    """SPEC 5.3. Returns {"next": cloned occurrence or None,
    "needs_next": [open linked items with no planned activity]} for the UI prompt."""
    if user is not None:
        require_edit(user, a)
    if a.done:
        raise Validation("این فعالیت قبلاً انجام شده است")
    if a.requires_result and not (result or "").strip():
        raise Validation("برای بستن این فعالیت نتیجه را بنویسید")
    if outcome is not None and outcome not in OUTCOMES:
        raise Validation("پیامد معتبر نیست")
    now = now or utcnow()
    a.done, a.done_at, a.done_by = True, now, _uid(user)
    a.result, a.outcome = (result or None), outcome
    nxt = None
    if a.recurrence_rule:
        nxt = await _clone_next(session, a)
    t = await session.get(ActivityType, a.type_id)
    if (t is not None and t.is_contact) or a.followup_rule_id:
        if a.person_id:
            await people_svc.contact_activity_done(session, "person", a.person_id, now)
        if a.company_id:
            await people_svc.contact_activity_done(session, "company", a.company_id, now)
    await session.flush()
    items = await recompute_items(session, item_ids_of(a))
    emit(session, "activity.completed", "activity", a.id, {**_payload(a), "outcome": outcome,
                                                           "is_contact": bool(t and t.is_contact)})
    needs_next = [i for i in items if i.status == "open" and not i.has_next_activity]
    return {"next": nxt, "needs_next": needs_next}


async def uncomplete(session, a: Activity, user=None) -> Activity:
    require_edit(user, a)
    if not a.done:
        return a
    a.done, a.done_at, a.done_by, a.outcome = False, None, None, None
    emit(session, "activity.reopened", "activity", a.id, _payload(a))
    await session.flush()
    await recompute_items(session, item_ids_of(a))
    return a


async def _clone_next(session, a: Activity) -> Activity | None:
    rule = parse_rule(a.recurrence_rule)
    template = a
    if a.recurrence_parent_id and a.recurrence_parent_id != a.id:
        template = await session.get(Activity, a.recurrence_parent_id) or a
    anchor = template.series_date or template.due_date
    current = a.series_date or a.due_date
    nd = next_date(rule, current, anchor)
    idx = (a.recurrence_index or 1) + 1
    if rule.until and nd > rule.until:
        return None
    if rule.count and idx > rule.count:
        return None
    # skip ahead when an occurrence was completed very late: never create one in the past
    today = jalali.tehran_today()
    guard = 0
    while nd < today and guard < 1000:
        nd = next_date(rule, nd, anchor)
        idx += 1
        guard += 1
        if (rule.until and nd > rule.until) or (rule.count and idx > rule.count):
            return None
    n = Activity(type_id=a.type_id, title=template.title, description=template.description, due_date=nd,
                 due_time=template.due_time, due_at=due_at_of(nd, template.due_time),
                 duration_min=template.duration_min, owner_id=template.owner_id, created_by=a.created_by,
                 requires_result=template.requires_result, person_id=a.person_id, company_id=a.company_id,
                 item_id=a.item_id, extra_item_ids=list(a.extra_item_ids or []), recurrence_rule=a.recurrence_rule,
                 recurrence_parent_id=template.id, recurrence_index=idx, series_date=nd, source=a.source,
                 followup_rule_id=a.followup_rule_id)
    session.add(n)
    await session.flush()
    for r in (await session.execute(select(ActivityReminder).where(ActivityReminder.activity_id == a.id))).scalars().all():
        session.add(ActivityReminder(activity_id=n.id, offset_min=r.offset_min, channel=r.channel))
    emit(session, "activity.created", "activity", n.id, {**_payload(n), "recurrence_of": str(a.id)})
    return n


# ---------------- reminders (SPEC 5.3) ----------------

async def due_reminders(session, now: datetime | None = None):
    now = now or utcnow()
    rows = (await session.execute(
        select(ActivityReminder, Activity).join(Activity, Activity.id == ActivityReminder.activity_id)
        .where(ActivityReminder.sent_at.is_(None), Activity.done.is_(False), Activity.deleted_at.is_(None),
               ActivityReminder.tenant_id == current_tenant_id(),
               Activity.due_at - func.make_interval(0, 0, 0, 0, 0, ActivityReminder.offset_min) <= now)
        .with_for_update(of=ActivityReminder, skip_locked=True))).all()
    return rows


# Part 7: channel -> async (session, user, activity, text) -> bool; the bot framework registers telegram/bale.
REMINDER_CHANNELS: dict = {}


async def send_reminders(session, now: datetime | None = None) -> int:
    """Runs every minute. Each reminder is delivered once; sent_at guards repeats."""
    from app.modules.identity.models import User
    now = now or utcnow()
    n = 0
    for r, a in await due_reminders(session, now):
        owner = await session.get(User, a.owner_id)
        if owner is not None and owner.is_active:
            when = "بدون ساعت" if a.due_time is None else jalali.fa_digits(a.due_time.strftime("%H:%M"))
            note = await notify(session, owner, "activity_note", f"یادآور: {a.title}",
                                body=f"{jalali.format_jalali_date(a.due_date)} — {when}",
                                link=f"/activities?open={a.id}")
            if r.channel != "inapp":
                fn = REMINDER_CHANNELS.get(r.channel)
                if fn is None:          # SMS to owner is not wired; Telegram/Bale register themselves (bots)
                    note.delivered = [*note.delivered, f"{r.channel}:pending"]
                else:
                    ok = await fn(session, owner, a, f"⏰ یادآور: {a.title}\n{jalali.format_jalali_date(a.due_date)} — {when}")
                    tag = r.channel if ok else (f"{r.channel}:pending" if ok is None else f"{r.channel}:failed")
                    note.delivered = [*note.delivered, tag]
        r.sent_at = now
        n += 1
    await session.flush()
    return n


# ---------------- periodic follow-up (Module 3.3) ----------------

async def _default_followup_type(session):
    return (await session.execute(select(ActivityType).where(
        ActivityType.tenant_id == current_tenant_id(), ActivityType.name == "تماس پیگیری"))).scalar_one_or_none() or (
        await session.execute(select(ActivityType).where(ActivityType.tenant_id == current_tenant_id(),
                                                         ActivityType.is_contact.is_(True))
                              .order_by(ActivityType.order).limit(1))).scalar_one_or_none()


async def sync_followup_activity(session, rule: FollowupRule) -> Activity | None:
    """One planned «پیگیری دوره‌ای» activity per active rule, due on rule.next_due_at."""
    existing = (await session.execute(select(Activity).where(
        Activity.followup_rule_id == rule.id, Activity.done.is_(False), _alive()))).scalars().all()
    if not rule.active or rule.next_due_at is None:
        for a in existing:
            a.deleted_at = utcnow()
        await session.flush()
        return None
    local = rule.next_due_at.astimezone(TEHRAN)
    t = await session.get(ActivityType, rule.activity_type_id) if rule.activity_type_id else None
    t = t or await _default_followup_type(session)
    if t is None:
        return None
    owner_id = rule.owner_id
    if owner_id is None:
        from app.modules.people.models import Company, Person
        M = Person if rule.entity == "person" else Company
        obj = await session.get(M, rule.entity_id)
        owner_id = obj.owner_id if obj else None
    if owner_id is None:
        return None
    if existing:
        a = existing[0]
        for extra in existing[1:]:
            extra.deleted_at = utcnow()
        a.due_date, a.due_time = local.date(), local.time().replace(second=0, microsecond=0)
        a.due_at = due_at_of(a.due_date, a.due_time)
        a.owner_id, a.type_id = owner_id, t.id
        await session.flush()
        return a
    a = Activity(type_id=t.id, title=f"{t.name} دوره‌ای", due_date=local.date(),
                 due_time=local.time().replace(second=0, microsecond=0), duration_min=t.default_duration_min,
                 owner_id=owner_id, source="followup", followup_rule_id=rule.id, series_date=local.date(),
                 **({"person_id": rule.entity_id} if rule.entity == "person" else {"company_id": rule.entity_id}))
    a.due_at = due_at_of(a.due_date, a.due_time)
    session.add(a)
    await session.flush()
    emit(session, "activity.created", "activity", a.id, _payload(a))
    return a


@subscribe("followup.scheduled", "followup.cancelled")
async def _on_followup(session, evt):
    rid = (evt.payload or {}).get("rule_id")
    if not rid:
        return
    rule = await session.get(FollowupRule, uuid.UUID(rid))
    if rule is not None:
        await sync_followup_activity(session, rule)


# ---------------- nightly ----------------

async def recompute_all(session) -> int:
    """All open items: time alone changes overdue, stagnant and rotten (SPEC 5.6)."""
    return await pipe_svc.recompute_all_health(session)


# ---------------- notes, comments, mentions ----------------

MENTION = re.compile(r"#([^\s#،؛؟.,!?:;()\[\]{}\"'«»]+)")


async def notify_mentions(session, author, user_ids, title, link):
    from app.modules.identity.models import User
    for uid in {str(u) for u in (user_ids or [])}:
        if author is not None and uid == str(author.id):
            continue
        u = await session.get(User, uuid.UUID(uid))
        if u is not None and u.is_active:
            await notify(session, u, "mention", title, link=link)


async def register_hashtags(session, names) -> None:
    """Every hashtag used in a note joins the catalog (active) the first time, so settings can rename or retire it."""
    from app.modules.activities.models import Hashtag
    if not names:
        return
    have = set((await session.execute(select(Hashtag.name).where(Hashtag.tenant_id == current_tenant_id(),
                                                                 Hashtag.name.in_(list(names))))).scalars().all())
    for n in names:
        if n not in have:
            session.add(Hashtag(name=n[:60]))
    await session.flush()


async def add_note(session, user, body: str, mentions=None, **links) -> Note:
    if not (body or "").strip():
        raise Validation("متن یادداشت خالی است")
    if not any(links.get(k) for k in ("person_id", "company_id", "item_id")):
        raise Validation("یادداشت باید به شخص، شرکت یا معامله مرتبط باشد")
    n = Note(body=body.strip(), hashtags=sorted(set(MENTION.findall(body))), author_id=_uid(user), **links)
    session.add(n)
    await session.flush()
    await register_hashtags(session, n.hashtags)
    emit(session, "note.created", "note", n.id, {k: str(v) for k, v in links.items() if v})
    item = await session.get(PipelineItem, links["item_id"]) if links.get("item_id") else None
    link = f"/{'cases' if item is not None and item.kind == 'case' else 'deals'}/{links['item_id']}" if links.get("item_id") else (
        f"/people/{links['person_id']}" if links.get("person_id") else f"/companies/{links.get('company_id')}")
    await notify_mentions(session, user, mentions, "در یک یادداشت از شما نام برده شد", link)
    return n


async def add_comment(session, user, parent_type: str, parent_id, body: str, mentions=None) -> Comment:
    if parent_type not in ("activity", "note"):
        raise Validation("نوع نامعتبر")
    if not (body or "").strip():
        raise Validation("متن نظر خالی است")
    M = Activity if parent_type == "activity" else Note
    parent = await session.get(M, parent_id)
    if parent is None:
        raise Validation("مورد پیدا نشد")
    c = Comment(parent_type=parent_type, parent_id=parent.id, body=body.strip(), author_id=_uid(user),
                mentions=[uuid.UUID(str(m)) for m in (mentions or [])])
    session.add(c)
    await session.flush()
    link = f"/activities?open={parent.id}" if parent_type == "activity" else None
    await notify_mentions(session, user, mentions, "در یک نظر از شما نام برده شد", link)
    # the owner of the activity hears about comments from others
    owner = getattr(parent, "owner_id", None) or getattr(parent, "author_id", None)
    if owner and user is not None and owner != user.id and str(owner) not in {str(m) for m in (mentions or [])}:
        from app.modules.identity.models import User
        o = await session.get(User, owner)
        if o is not None:
            await notify(session, o, "activity_note", "نظر جدید روی مورد شما", body=c.body[:120], link=link)
    return c
