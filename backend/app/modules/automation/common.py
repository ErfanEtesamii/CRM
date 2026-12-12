"""Shared helpers for the automation engine, cadences and assignment: the run context, time offsets,
record resolution, placeholder rendering and condition matching."""
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone
import uuid

from sqlalchemy import select

from app.core.base import utcnow
from app.core.context import current_tenant_id
from app.modules.identity.models import User
from app.modules.people.models import Person
from app.modules.pipelines.models import PipelineItem
from app.shared import filter_engine as fe
from app.shared import jalali
from app.shared.models import Holiday

TZ = jalali.TEHRAN
UNITS = {"minutes": "دقیقه", "hours": "ساعت", "days": "روز", "business_days": "روز کاری", "weeks": "هفته"}


class ActionError(Exception):
    """Permanent failure of one action: the run fails, other rules are not affected."""


class RetryableError(Exception):
    """Temporary failure (network, 5xx): the run is retried with backoff."""


class StopRun(Exception):
    """An action asked to end the run quietly (for example «continue only if…» did not match)."""
    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


# ---------------------------------------------------------------- time

async def holidays_set(session) -> set[date]:
    return set((await session.execute(select(Holiday.day).where(Holiday.tenant_id == current_tenant_id()))).scalars())


def add_offset(base: datetime, offset: dict | None, holidays: set[date] | None = None) -> datetime:
    """base + {value, unit}. Days keep the Tehran wall-clock time; business days skip Fridays and holidays."""
    offset = offset or {}
    v, unit = int(offset.get("value") or 0), offset.get("unit") or "minutes"
    if unit == "minutes":
        return base + timedelta(minutes=v)
    if unit == "hours":
        return base + timedelta(hours=v)
    local = base.astimezone(TZ)
    if unit == "weeks":
        return (local + timedelta(weeks=v)).astimezone(timezone.utc)
    if unit == "days":
        return (local + timedelta(days=v)).astimezone(timezone.utc)
    if unit == "business_days":
        d = jalali.add_business_days(local.date(), v, holidays or set())
        return datetime.combine(d, local.timetz().replace(tzinfo=None), tzinfo=TZ).astimezone(timezone.utc)
    raise ValueError(f"unit {unit}")


def at_time(dt: datetime, hhmm: str | None) -> datetime:
    if not hhmm:
        return dt
    h, m = (int(x) for x in hhmm.split(":")[:2])
    local = dt.astimezone(TZ)
    return datetime.combine(local.date(), time(h, m), tzinfo=TZ).astimezone(timezone.utc)


def describe_offset(offset: dict | None) -> str:
    v = int((offset or {}).get("value") or 0)
    if v == 0:
        return "همین الان"
    unit = UNITS.get((offset or {}).get("unit") or "minutes", "دقیقه")
    return f"{jalali.fa_digits(abs(v))} {unit} {'بعد' if v > 0 else 'قبل'}"


# ---------------------------------------------------------------- run context

@dataclass
class RunCtx:
    session: object
    rule_name: str = ""
    rule_id: uuid.UUID | None = None
    step: int = 0
    payload: dict = field(default_factory=dict)          # trigger payload (+ "extra" for placeholders)
    entity_key: str | None = None                        # deal | case | person | company | activity
    entity_id: uuid.UUID | None = None
    user: User | None = None                             # «run as» user, None = system
    depth: int = 0
    now: datetime = field(default_factory=utcnow)
    fire_at: datetime | None = None
    dry: bool = False
    run_id: uuid.UUID | None = None
    _item: PipelineItem | None = None
    _item_loaded: bool = False

    async def item(self) -> PipelineItem | None:
        if self._item_loaded:
            return self._item
        self._item_loaded = True
        s = self.session
        if self.entity_key in ("deal", "case") and self.entity_id:
            self._item = await s.get(PipelineItem, self.entity_id)
        elif self.entity_key == "activity" and self.entity_id:
            from app.modules.activities.models import Activity
            a = await s.get(Activity, self.entity_id)
            self._item = await s.get(PipelineItem, a.item_id) if a is not None and a.item_id else None
        elif self.payload.get("item_id"):
            self._item = await s.get(PipelineItem, uuid.UUID(str(self.payload["item_id"])))
        if self._item is not None and self._item.deleted_at is not None:
            self._item = None
        return self._item

    async def person_id(self):
        it = await self.item()
        if it is not None and it.person_id:
            return it.person_id
        if self.entity_key == "person":
            return self.entity_id
        if self.entity_key == "activity" and self.entity_id:
            from app.modules.activities.models import Activity
            a = await self.session.get(Activity, self.entity_id)
            if a is not None and a.person_id:
                return a.person_id
        pid = self.payload.get("person_id")
        return uuid.UUID(str(pid)) if pid else None


async def custom_value(session, item: PipelineItem | None, key: str):
    """Value of a custom field of a deal/case by its key (the JSON is keyed by definition id)."""
    if item is None:
        return None
    from app.shared.custom_fields import defs_for
    for d in await defs_for(session, item.kind):
        if d.key == key:
            return (item.custom or {}).get(str(d.id))
    return None


async def placeholders(ctx: RunCtx) -> dict:
    """Everything {{x.y}} can use: the SMS context plus run extras and the shipping code."""
    from app.modules.sms import service as sms
    it = await ctx.item()
    pid = await ctx.person_id()
    extra = dict(ctx.payload.get("extra") or {})
    if it is not None:
        tc = await custom_value(ctx.session, it, "tracking_code")
        carrier = await custom_value(ctx.session, it, "carrier")
        extra.setdefault("shipment.tracking_code", tc)
        extra.setdefault("shipment.carrier", carrier)
    return await sms.build_context(ctx.session, person_id=pid, item_id=it.id if it else None, user=ctx.user,
                                   extra=extra)


async def render_text(ctx: RunCtx, text: str | None) -> str:
    from app.modules.sms import service as sms
    out, _ = sms.render(text or "", await placeholders(ctx))
    return out


async def render_json(ctx: RunCtx, value):
    if isinstance(value, str):
        return await render_text(ctx, value)
    if isinstance(value, list):
        return [await render_json(ctx, v) for v in value]
    if isinstance(value, dict):
        return {k: await render_json(ctx, v) for k, v in value.items()}
    return value


# ---------------------------------------------------------------- conditions

def is_empty_filter(node) -> bool:
    return not node or (isinstance(node, dict) and "field" not in node and not node.get("items"))


async def conditions_match(session, conditions: dict | None, entity_key: str | None, entity_id) -> bool:
    """Module 2 filter evaluated on the triggering record (SPEC 9.3). No conditions = always true."""
    if is_empty_filter(conditions):
        return True
    if entity_key is None or entity_id is None or entity_key not in fe.REGISTRY:
        return False
    await fe.sync_entity(session, entity_key)
    model = fe.REGISTRY[entity_key].model
    stmt = fe.apply_filter(select(model.id).where(model.id == entity_id), conditions, entity_key, user=None)
    return (await session.execute(stmt.limit(1))).first() is not None


def item_path(item: PipelineItem) -> str:
    return f"/{'deals' if item.kind == 'deal' else 'cases'}/{item.id}"
