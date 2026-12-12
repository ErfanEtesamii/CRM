"""Module 4 service: every stage change goes through move_stage(); won / lost / reopen /
close rules (4.5); case -> deal conversion; deal lines and amount; stage and pipeline
deletion with item migration; forecast (4.6); health flags (stub until Module 5)."""
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import uuid

from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import money
from app.core.audit import write_audit
from app.core.base import utcnow
from app.core.context import current_actor, current_tenant_id
from app.core.events import emit
from app.core.visibility import can
from app.modules.identity.service import Conflict
from app.modules.pipelines.models import (DealLine, ItemLink, ItemPerson, LostReason, Pipeline, PipelineItem,
                                          Source, Stage, StageHistory, Tag)
from app.shared import jalali
from app.shared.search import build_search_text
from app.shared.sequences import next_number

MANAGE = {"deal": "deals.manage", "case": "cases.manage"}
CONVERTED_STAGE = "معامله ایجاد شد"


class Forbidden(Exception):
    def __init__(self, permission: str):
        super().__init__("شما اجازه این کار را ندارید")
        self.permission = permission


class StaleVersion(Conflict):
    def __init__(self):
        super().__init__("این مورد همین الان توسط کاربر دیگری تغییر کرد؛ صفحه را دوباره بارگذاری کنید")


class NeedsConfirmation(Exception):
    """mark_won found planned activities: the UI must ask «لغو شوند یا بمانند؟» (never silent)."""
    def __init__(self, planned: list[dict]):
        super().__init__("فعالیت‌های برنامه‌ریزی‌شده باز دارد")
        self.planned = planned


def require(user, permission: str):
    if user is not None and not can(user, permission):
        raise Forbidden(permission)


# ---------------- extension points for later modules ----------------

# Module 5: async (session, item) -> [{"id","title","due_at"}] of planned (not done) activities
OPEN_ACTIVITIES: list[Callable[..., Awaitable[list[dict]]]] = []
# Module 5: async (session, item, action) where action is "cancel" | "keep"
CLOSE_ACTIVITIES: list[Callable[..., Awaitable[None]]] = []
# Module 5 replaces the stub health computation: async (session, item, now) -> None
HEALTH_PROVIDERS: list[Callable[..., Awaitable[None]]] = []


def register_open_activities(fn):
    OPEN_ACTIVITIES.append(fn)
    return fn


def register_close_activities(fn):
    CLOSE_ACTIVITIES.append(fn)
    return fn


def register_health_provider(fn):
    HEALTH_PROVIDERS.append(fn)
    return fn


# ---------------- helpers ----------------

async def stage_of(session, stage_id) -> Stage:
    st = await session.get(Stage, stage_id)
    if st is None or st.tenant_id != current_tenant_id() or st.deleted_at is not None:
        raise Conflict("مرحله پیدا نشد")
    return st


async def pipeline_of(session, pipeline_id) -> Pipeline:
    p = await session.get(Pipeline, pipeline_id)
    if p is None or p.tenant_id != current_tenant_id():
        raise Conflict("کاریز پیدا نشد")
    return p


async def stages(session, pipeline_id) -> list[Stage]:
    return list((await session.execute(select(Stage).where(
        Stage.pipeline_id == pipeline_id, Stage.deleted_at.is_(None)).order_by(Stage.order))).scalars())


async def first_stage(session, pipeline_id) -> Stage:
    st = await stages(session, pipeline_id)
    if not st:
        raise Conflict("این کاریز هیچ مرحله‌ای ندارد")
    return st[0]


def _actor_user_id():
    a = current_actor()
    return a.id if a.type == "user" else None


def refresh_search(item: PipelineItem):
    item.search_text = build_search_text(item.title, str(item.number), item.external_ref)


def check_version(item: PipelineItem, version: int | None):
    if version is not None and int(version) != item.version:
        raise StaleVersion()


def bump(item: PipelineItem):
    item.version = (item.version or 0) + 1


# ---------------- health (stub until Module 5) ----------------

async def recompute_health(session, item: PipelineItem, now: datetime | None = None):
    """Stagnant and rotten flags from the stage thresholds (SPEC 5.4-5.6 refine them in Part 4).
    Rotten counts days since the last done activity, or since creation when there is none."""
    now = now or utcnow()
    if HEALTH_PROVIDERS:
        for fn in HEALTH_PROVIDERS:
            await fn(session, item, now)
        return
    if item.status != "open":
        item.is_stagnant = item.is_rotten = False
        return
    st = await session.get(Stage, item.stage_id)
    pl = await session.get(Pipeline, item.pipeline_id)
    entered = item.stage_entered_at or now
    item.is_stagnant = bool(st and st.stagnant_days and now - entered >= timedelta(days=st.stagnant_days))
    rotten_days = (st.rotten_days if st else None) or (pl.global_rotten_days if pl else None)
    last = item.last_activity_done_at or item.created_at or now
    item.is_rotten = bool(rotten_days and now - last >= timedelta(days=rotten_days))


async def recompute_all_health(session) -> int:
    n = 0
    items = (await session.execute(select(PipelineItem).where(
        PipelineItem.status == "open", PipelineItem.deleted_at.is_(None),
        PipelineItem.tenant_id == current_tenant_id()))).scalars().all()
    now = utcnow()
    with session.no_autoflush:
        for it in items:
            before = (it.is_stagnant, it.is_rotten)
            await recompute_health(session, it, now)
            n += before != (it.is_stagnant, it.is_rotten)
    session.info["skip_audit"] = True        # flag changes are computed, not user edits
    try:
        await session.flush()
    finally:
        session.info.pop("skip_audit", None)
    return n


# ---------------- create / update ----------------

async def create_item(session: AsyncSession, *, kind: str, title: str, pipeline_id=None, stage_id=None,
                      owner_id=None, user=None, external_ref: str | None = None, person_id=None,
                      company_id=None, amount: int | None = None, tags=(), lines: list[dict] | None = None,
                      **fields) -> tuple[PipelineItem, bool]:
    """Returns (item, created). An existing external_ref returns that item (idempotent sync)."""
    if kind not in MANAGE:
        raise Conflict("نوع نامعتبر")
    require(user, MANAGE[kind])
    if external_ref:
        ex = (await session.execute(select(PipelineItem).where(
            PipelineItem.tenant_id == current_tenant_id(), PipelineItem.external_ref == external_ref,
        ))).scalar_one_or_none()
        if ex is not None:
            return ex, False
    if not (title or "").strip():
        raise Conflict("عنوان را وارد کنید")
    if stage_id:
        st = await stage_of(session, stage_id)
        pl = await pipeline_of(session, st.pipeline_id)
    else:
        pl = await pipeline_of(session, pipeline_id)
        st = await first_stage(session, pl.id)
    if pl.kind != kind:
        raise Conflict("این کاریز برای این نوع نیست")
    if pl.archived:
        raise Conflict("این کاریز بایگانی شده است")
    now = utcnow()
    item = PipelineItem(
        kind=kind, number=await next_number(session, kind), title=title.strip(), pipeline_id=pl.id,
        stage_id=st.id, status="open", owner_id=owner_id or (user.id if user else None), person_id=person_id,
        company_id=company_id, external_ref=external_ref or None, stage_entered_at=now, tags=list(tags or []),
        probability=st.default_probability if (kind == "deal" and pl.use_probability) else None,
        amount=int(amount or 0), amount_manual=amount is not None and bool(lines),
        created_by=user.id if user else None, **fields)
    if kind == "case":
        item.amount = 0
    refresh_search(item)
    session.add(item)
    await session.flush()
    session.add(StageHistory(item_id=item.id, from_stage_id=None, to_stage_id=st.id, from_pipeline_id=None,
                             to_pipeline_id=pl.id, moved_at=now, moved_by=_actor_user_id(),
                             actor_type=current_actor().type))
    if lines and kind == "deal":
        await set_lines(session, item, lines)
        if amount is not None:
            item.amount, item.amount_manual = int(amount), int(amount) != lines_sum(await get_lines(session, item.id))
    await recompute_health(session, item, now)
    emit(session, f"{kind}.created", "pipeline_items", item.id,
         {"title": item.title, "pipeline_id": pl.id, "stage_id": st.id, "person_id": person_id})
    return item, True


EDITABLE = {"title", "owner_id", "related_user_ids", "person_id", "company_id", "source_id", "referrer_person_id",
            "tags", "description", "custom", "priority", "expected_close_date", "amount", "currency",
            "payment_status", "probability"}


async def update_item(session, item: PipelineItem, data: dict, user=None, version: int | None = None):
    require(user, MANAGE[item.kind])
    check_version(item, version)
    bad = set(data) - EDITABLE
    if bad:
        raise Conflict(f"فیلد قابل ویرایش نیست: {', '.join(sorted(bad))}")
    if "stage_id" in data or "status" in data:
        raise Conflict("برای تغییر مرحله یا وضعیت از جابه‌جایی استفاده کنید")
    if "probability" in data:
        p = data["probability"]
        if p is not None and not 0 <= int(p) <= 100:
            raise Conflict("احتمال باید بین ۰ تا ۱۰۰ باشد")
        item.probability_manual = True
    if "amount" in data:
        has_lines = bool(await get_lines(session, item.id))
        item.amount_manual = has_lines
        data["amount"] = int(data["amount"] or 0)
    if "title" in data and not (data["title"] or "").strip():
        raise Conflict("عنوان را وارد کنید")
    changed = {}
    for k, v in data.items():
        before = getattr(item, k)
        if before != v:
            changed[k] = {"from": before, "to": v}
        setattr(item, k, v)
    refresh_search(item)
    bump(item)
    await session.flush()
    if changed:     # Module 9 «field changed» trigger and pending cadence steps listen to this
        emit(session, f"{item.kind}.updated", "pipeline_items", item.id,
             {"kind": item.kind, "changes": changed, "owner_id": item.owner_id})
    return item


# ---------------- 4.3 the single stage-move path ----------------

async def move_stage(session, item: PipelineItem, to_stage_id, user=None, version: int | None = None,
                     actor_type: str | None = None) -> PipelineItem:
    if user is not None:
        require(user, MANAGE[item.kind])
    check_version(item, version)
    if item.status != "open":
        raise Conflict("فقط موارد باز جابه‌جا می‌شوند")
    to_stage = await stage_of(session, to_stage_id)
    if to_stage.id == item.stage_id:
        return item
    to_pipe = await pipeline_of(session, to_stage.pipeline_id)
    if to_pipe.kind != item.kind:
        raise Conflict("معامله فقط به کاریزهای معامله و کارت فقط به کاریزهای کارت منتقل می‌شود")
    if to_pipe.archived:
        raise Conflict("این کاریز بایگانی شده است")
    from_stage_id, from_pipe_id = item.stage_id, item.pipeline_id
    now = utcnow()
    item.stage_id, item.pipeline_id, item.stage_entered_at = to_stage.id, to_pipe.id, now
    if item.kind == "deal":
        if not to_pipe.use_probability:
            item.probability = None
        elif not item.probability_manual:            # a manual value set since the last move survives it
            item.probability = to_stage.default_probability
    item.probability_manual = False
    bump(item)
    session.add(StageHistory(item_id=item.id, from_stage_id=from_stage_id, to_stage_id=to_stage.id,
                             from_pipeline_id=from_pipe_id, to_pipeline_id=to_pipe.id, moved_at=now,
                             moved_by=_actor_user_id(), actor_type=actor_type or current_actor().type))
    await recompute_health(session, item, now)
    await session.flush()
    emit(session, "item.stage_changed", "pipeline_items", item.id,
         {"kind": item.kind, "from_stage_id": from_stage_id, "to_stage_id": to_stage.id,
          "from_pipeline_id": from_pipe_id, "to_pipeline_id": to_pipe.id, "is_final": to_stage.is_final})
    return item


# ---------------- 4.5 won / lost / reopen / close ----------------

async def planned_activities(session, item) -> list[dict]:
    out = []
    for fn in OPEN_ACTIVITIES:
        out.extend(await fn(session, item) or [])
    return out


async def mark_won(session, item: PipelineItem, user=None, planned_action: str | None = None,
                   version: int | None = None):
    require(user, "deals.mark_won")
    check_version(item, version)
    if item.kind != "deal":
        raise Conflict("کارت‌ها موفق/ناموفق ندارند؛ از «بستن کارت» استفاده کنید")
    if item.status != "open":
        raise Conflict("فقط معامله جاری را می‌توان موفق کرد")
    planned = await planned_activities(session, item)
    if planned and planned_action not in ("cancel", "keep"):
        raise NeedsConfirmation(planned)
    if planned:
        for fn in CLOSE_ACTIVITIES:
            await fn(session, item, planned_action)
    item.status, item.won_at = "won", utcnow()
    item.lost_at = item.lost_reason_id = item.lost_note = None
    bump(item)
    await recompute_health(session, item)
    await session.flush()
    emit(session, "deal.won", "pipeline_items", item.id,
         {"amount": item.amount, "person_id": item.person_id, "owner_id": item.owner_id,
          "pipeline_id": item.pipeline_id, "planned_action": planned_action})
    return item


async def mark_lost(session, item: PipelineItem, reason_id, note: str | None = None, user=None,
                    version: int | None = None):
    require(user, "deals.mark_lost")
    check_version(item, version)
    if item.kind != "deal":
        raise Conflict("کارت‌ها موفق/ناموفق ندارند؛ از «بستن کارت» استفاده کنید")
    if item.status != "open":
        raise Conflict("فقط معامله جاری را می‌توان ناموفق کرد")
    if reason_id is None:
        raise Conflict("دلیل شکست را انتخاب کنید")
    r = await session.get(LostReason, reason_id)
    if r is None or r.tenant_id != current_tenant_id():
        raise Conflict("دلیل شکست پیدا نشد")
    item.status, item.lost_at, item.lost_reason_id, item.lost_note = "lost", utcnow(), r.id, note
    item.won_at = None
    bump(item)
    await recompute_health(session, item)
    await session.flush()
    emit(session, "deal.lost", "pipeline_items", item.id,
         {"reason_id": r.id, "reason": r.name, "person_id": item.person_id, "owner_id": item.owner_id})
    return item


async def close_case(session, item: PipelineItem, user=None, version: int | None = None):
    require(user, "cases.manage")
    check_version(item, version)
    if item.kind != "case":
        raise Conflict("فقط کارت‌ها بسته می‌شوند")
    if item.status != "open":
        raise Conflict("این کارت قبلاً بسته شده است")
    item.status, item.closed_at = "closed", utcnow()
    bump(item)
    await recompute_health(session, item)
    await session.flush()
    emit(session, "case.closed", "pipeline_items", item.id, {"person_id": item.person_id})
    return item


async def reopen(session, item: PipelineItem, user=None, version: int | None = None):
    require(user, MANAGE[item.kind])
    if item.kind == "deal":
        if item.status == "won":
            require(user, "deals.mark_won")
        elif item.status == "lost":
            require(user, "deals.mark_lost")
    check_version(item, version)
    if item.status == "open":
        raise Conflict("این مورد همین الان باز است")
    was = item.status
    if not (await session.get(Stage, item.stage_id)) or (await session.get(Stage, item.stage_id)).deleted_at:
        item.stage_id = (await first_stage(session, item.pipeline_id)).id
    item.status = "open"
    item.won_at = item.lost_at = item.closed_at = None      # history stays in audit + stage_history
    item.lost_reason_id = item.lost_note = None
    bump(item)
    await recompute_health(session, item)
    await session.flush()
    emit(session, "deal.reopened" if item.kind == "deal" else "case.reopened", "pipeline_items", item.id,
         {"was": was, "person_id": item.person_id})
    return item


async def convert_case_to_deal(session, case: PipelineItem, pipeline_id, user=None, title: str | None = None):
    require(user, "cases.manage")
    require(user, "deals.manage")
    if case.kind != "case" or case.status != "open":
        raise Conflict("فقط کارت باز را می‌توان به معامله تبدیل کرد")
    deal, _ = await create_item(session, kind="deal", title=title or case.title, pipeline_id=pipeline_id,
                                owner_id=case.owner_id, person_id=case.person_id, company_id=case.company_id,
                                tags=case.tags, source_id=case.source_id, referrer_person_id=case.referrer_person_id,
                                user=user)
    session.add(ItemLink(item_id=case.id, linked_item_id=deal.id))
    session.add(ItemLink(item_id=deal.id, linked_item_id=case.id))
    conv = next((s for s in await stages(session, case.pipeline_id) if s.name == CONVERTED_STAGE), None)
    if conv is not None and conv.id != case.stage_id:
        await move_stage(session, case, conv.id)
    case.status, case.closed_at = "closed", utcnow()
    bump(case)
    await recompute_health(session, case)
    await session.flush()
    emit(session, "case.converted", "pipeline_items", case.id, {"deal_id": deal.id})
    emit(session, "case.closed", "pipeline_items", case.id, {"person_id": case.person_id})
    return deal


async def duplicate_item(session, item: PipelineItem, user=None) -> PipelineItem:
    copy, _ = await create_item(
        session, kind=item.kind, title=f"{item.title} (کپی)", stage_id=item.stage_id
        if (await session.get(Stage, item.stage_id)).deleted_at is None else None,
        pipeline_id=item.pipeline_id, owner_id=item.owner_id, person_id=item.person_id, company_id=item.company_id,
        tags=item.tags, source_id=item.source_id, referrer_person_id=item.referrer_person_id,
        description=item.description, custom=dict(item.custom or {}), priority=item.priority,
        expected_close_date=item.expected_close_date, currency=item.currency,
        related_user_ids=list(item.related_user_ids or []), user=user,
        lines=[_line_dict(ln) for ln in await get_lines(session, item.id)] or None,
        amount=item.amount if item.amount_manual or not await get_lines(session, item.id) else None)
    for ip in (await session.execute(select(ItemPerson).where(ItemPerson.item_id == item.id))).scalars():
        session.add(ItemPerson(item_id=copy.id, person_id=ip.person_id, role=ip.role))
    await session.flush()
    return copy


async def soft_delete(session, item: PipelineItem, user=None):
    require(user, MANAGE[item.kind])
    item.deleted_at, item.deleted_by = utcnow(), user.id if user else None
    await session.flush()
    emit(session, f"{item.kind}.deleted", "pipeline_items", item.id, {"title": item.title})


# ---------------- deal lines and amount (4.7) ----------------

def line_total(qty, unit_price, discount_type="amount", discount_value=0, tax_percent=0) -> int:
    """Same arithmetic as invoices and the frontend (app.core.money, SPEC 6.3.1)."""
    return money.line_total(qty, unit_price, discount_type, discount_value, tax_percent)


async def get_lines(session, item_id) -> list[DealLine]:
    return list((await session.execute(select(DealLine).where(DealLine.item_id == item_id)
                                       .order_by(DealLine.order))).scalars())


def lines_sum(lines) -> int:
    return sum(int(ln.line_total or 0) for ln in lines)


def _line_dict(ln: DealLine) -> dict:
    return {"product_id": ln.product_id, "title": ln.title_snapshot, "qty": ln.qty, "unit_price": ln.unit_price,
            "discount_type": ln.discount_type, "discount_value": ln.discount_value, "tax_percent": ln.tax_percent}


async def set_lines(session, item: PipelineItem, lines: list[dict], user=None, keep_manual_amount: bool = False):
    if item.kind != "deal":
        raise Conflict("فقط معامله محصول دارد")
    if user is not None:
        require(user, "deals.manage")
    old = await get_lines(session, item.id)
    old_desc = [f"{ln.title_snapshot} × {ln.qty}" for ln in old]
    for ln in old:
        await session.delete(ln)
    new = []
    for i, d in enumerate(lines or []):
        title = (d.get("title") or d.get("title_snapshot") or "").strip()
        if not title:
            raise Conflict("عنوان محصول را وارد کنید")
        if Decimal(str(d.get("qty") or 0)) <= 0:
            raise Conflict("تعداد باید بیشتر از صفر باشد")
        dt = d.get("discount_type") or "amount"
        if dt not in ("amount", "percent"):
            raise Conflict("نوع تخفیف نامعتبر")
        ln = DealLine(item_id=item.id, product_id=d.get("product_id"), title_snapshot=title, qty=d.get("qty") or 1,
                      unit_price=int(d.get("unit_price") or 0), discount_type=dt,
                      discount_value=d.get("discount_value") or 0, tax_percent=d.get("tax_percent") or 0, order=i,
                      line_total=line_total(d.get("qty") or 1, d.get("unit_price"), dt, d.get("discount_value"),
                                            d.get("tax_percent")))
        session.add(ln)
        new.append(ln)
    if not (item.amount_manual and keep_manual_amount):
        item.amount, item.amount_manual = lines_sum(new), False
    bump(item)
    await session.flush()
    emit(session, "deal.lines_changed", "pipeline_items", item.id, {})
    write_audit(session, "update", entity_type="pipeline_items", entity_id=item.id, entity_label_=item.title,
                changes=[{"field": "lines", "label": "محصولات", "old": old_desc, "new": [
                    f"{ln.title_snapshot} × {ln.qty}" for ln in new],
                    "old_display": "، ".join(old_desc) or "—",
                    "new_display": "، ".join(f"{ln.title_snapshot} × {ln.qty}" for ln in new) or "—"}])
    return new


# ---------------- pipeline editor, stage and pipeline deletion (4.2.6, 4.7) ----------------

@dataclass
class StageIn:
    name: str
    id: uuid.UUID | None = None
    emoji: str | None = None
    description: str | None = None
    default_probability: int = 0
    stagnant_days: int | None = None
    rotten_days: int | None = None
    is_final: bool = False


async def save_pipeline(session, *, kind: str, name: str, stages_in: list[StageIn], pipeline_id=None,
                        use_probability: bool = True, global_rotten_days: int | None = None,
                        removed: dict | None = None, user=None) -> Pipeline:
    """One save for the editor. `removed` maps deleted stage id -> target stage id for its items."""
    require(user, "settings.manage")
    if not (name or "").strip():
        raise Conflict("نام کاریز را وارد کنید")
    if not stages_in:
        raise Conflict("کاریز باید دست‌کم یک مرحله داشته باشد")
    for s in stages_in:
        if not (s.name or "").strip():
            raise Conflict("نام همه مراحل را وارد کنید")
        if not 0 <= int(s.default_probability or 0) <= 100:
            raise Conflict("احتمال باید بین ۰ تا ۱۰۰ باشد")
        for v in (s.stagnant_days, s.rotten_days):
            if v is not None and int(v) < 1:
                raise Conflict("تعداد روز شاخص باید دست‌کم ۱ باشد")
    if pipeline_id:
        pl = await pipeline_of(session, pipeline_id)
        if pl.kind != kind:
            raise Conflict("نوع کاریز را نمی‌توان تغییر داد")
    else:
        top = (await session.execute(select(func.max(Pipeline.order)).where(
            Pipeline.tenant_id == current_tenant_id(), Pipeline.kind == kind))).scalar() or 0
        pl = Pipeline(kind=kind, order=top + 1)
        session.add(pl)
    pl.name, pl.use_probability = name.strip(), bool(use_probability)
    pl.global_rotten_days = global_rotten_days or None
    await session.flush()
    existing = {s.id: s for s in await stages(session, pl.id)}
    keep_ids = {s.id for s in stages_in if s.id}
    unknown = keep_ids - set(existing)
    if unknown:
        raise Conflict("مرحله‌ای که ویرایش می‌کنید به این کاریز تعلق ندارد")
    saved: list[Stage] = []
    for i, s in enumerate(stages_in):
        st = existing.get(s.id) if s.id else None
        if st is None:
            st = Stage(pipeline_id=pl.id)
            session.add(st)
        st.name, st.emoji, st.description = s.name.strip(), s.emoji or None, s.description or None
        st.order, st.default_probability = i, int(s.default_probability or 0)
        st.stagnant_days, st.rotten_days, st.is_final = s.stagnant_days or None, s.rotten_days or None, s.is_final
        saved.append(st)
    await session.flush()
    removed = {uuid.UUID(str(k)): (uuid.UUID(str(v)) if v else None) for k, v in (removed or {}).items()}
    for sid, st in existing.items():
        if sid in keep_ids:
            continue
        await delete_stage(session, st, removed.get(sid), user=None)
    return pl


async def delete_stage(session, stage: Stage, target_stage_id, user=None) -> int:
    """Items in the stage (any status) move to the target; open ones get a stage_history row."""
    if user is not None:
        require(user, "settings.manage")
    items = (await session.execute(select(PipelineItem).where(PipelineItem.stage_id == stage.id))).scalars().all()
    if items:
        if not target_stage_id:
            raise Conflict(f"مرحله «{stage.name}» {jalali.fa_digits(len(items))} مورد دارد؛ "
                           "مرحله مقصد را برای انتقال آن‌ها انتخاب کنید")
        target = await stage_of(session, target_stage_id)
        if target.id == stage.id:
            raise Conflict("مرحله مقصد نمی‌تواند همان مرحله حذف‌شده باشد")
        tp = await pipeline_of(session, target.pipeline_id)
        if tp.kind != (await pipeline_of(session, stage.pipeline_id)).kind:
            raise Conflict("مرحله مقصد باید از همان نوع کاریز باشد")
        now = utcnow()
        for it in items:
            if it.status == "open":
                session.add(StageHistory(item_id=it.id, from_stage_id=stage.id, to_stage_id=target.id,
                                         from_pipeline_id=it.pipeline_id, to_pipeline_id=tp.id, moved_at=now,
                                         moved_by=_actor_user_id(), actor_type=current_actor().type))
                it.stage_entered_at = now
            it.stage_id, it.pipeline_id = target.id, tp.id
            bump(it)
    others = (await session.execute(select(func.count()).select_from(Stage).where(
        Stage.pipeline_id == stage.pipeline_id, Stage.deleted_at.is_(None), Stage.id != stage.id))).scalar_one()
    if not others:
        raise Conflict("آخرین مرحله کاریز را نمی‌توان حذف کرد")
    stage.deleted_at = utcnow()
    await session.flush()
    emit(session, "stage.deleted", "stages", stage.id, {"name": stage.name, "moved": len(items)})
    return len(items)


async def delete_pipeline(session, pl: Pipeline, target_stage_id=None, archive_items: bool = False,
                          user=None) -> int:
    """Pipelines are archived, never dropped (history keeps pointing at them). Their items are
    either moved to a stage of another pipeline of the same kind or stay archived with it."""
    require(user, "settings.manage")
    if pl.archived:
        raise Conflict("این کاریز قبلاً حذف شده است")
    left = (await session.execute(select(func.count()).select_from(Pipeline).where(
        Pipeline.tenant_id == current_tenant_id(), Pipeline.kind == pl.kind, Pipeline.archived.is_(False),
        Pipeline.id != pl.id))).scalar_one()
    if not left:
        raise Conflict("آخرین کاریز را نمی‌توان حذف کرد")
    items = (await session.execute(select(PipelineItem).where(
        PipelineItem.pipeline_id == pl.id, PipelineItem.deleted_at.is_(None)))).scalars().all()
    if items and not target_stage_id and not archive_items:
        raise Conflict("برای موارد این کاریز، مرحله مقصد را انتخاب کنید یا بایگانی را بزنید")
    moved = 0
    if items and target_stage_id:
        target = await stage_of(session, target_stage_id)
        tp = await pipeline_of(session, target.pipeline_id)
        if tp.id == pl.id or tp.kind != pl.kind or tp.archived:
            raise Conflict("مرحله مقصد باید در کاریز دیگری از همین نوع باشد")
        now = utcnow()
        for it in items:
            if it.status == "open":
                session.add(StageHistory(item_id=it.id, from_stage_id=it.stage_id, to_stage_id=target.id,
                                         from_pipeline_id=pl.id, to_pipeline_id=tp.id, moved_at=now,
                                         moved_by=_actor_user_id(), actor_type=current_actor().type))
                it.stage_entered_at = now
            it.stage_id, it.pipeline_id = target.id, tp.id
            bump(it)
            moved += 1
    pl.archived = True
    await session.flush()
    emit(session, "pipeline.deleted", "pipelines", pl.id,
         {"name": pl.name, "moved": moved, "archived_items": 0 if moved else len(items)})
    return moved


# ---------------- 4.6 forecast ----------------

def month_columns(start: date, n: int = 6) -> list[tuple[date, date]]:
    out, d = [], jalali.month_bounds(start)[0]
    for _ in range(n):
        a, b = jalali.month_bounds(d)
        out.append((a, b))
        d = b + timedelta(days=1)
    return out


def weighted(amount, probability) -> int:
    return int(Decimal(int(amount or 0)) * Decimal(int(probability or 0)) / 100)


async def forecast(session, base_stmt, start: date, n: int = 6) -> dict:
    """base_stmt: select(PipelineItem) already filtered (pipeline, open deals, visibility)."""
    cols = month_columns(start, n)
    rows = (await session.execute(base_stmt)).scalars().all()
    out = []
    for a, b in cols:
        deals = [d for d in rows if d.expected_close_date and a <= d.expected_close_date <= b]
        out.append({"start": a, "end": b, "label": jalali.month_name(a), "count": len(deals),
                    "raw": sum(int(d.amount or 0) for d in deals),
                    "weighted": sum(weighted(d.amount, d.probability) for d in deals), "items": deals})
    no_date = [d for d in rows if d.expected_close_date is None]
    return {"columns": out, "no_date": {"count": len(no_date), "raw": sum(int(d.amount or 0) for d in no_date),
                                        "items": no_date}}


# ---------------- lookups seeded per tenant ----------------

DEFAULT_LOST_REASONS = ["قیمت بالا", "خرید از رقیب", "عدم پاسخگویی مشتری", "منصرف شد", "موجود نبودن کالا",
                        "زمان تحویل طولانی", "سایر"]
DEFAULT_SOURCES = ["سایت فرازهنر", "اینستاگرام", "دیجی‌کالا", "باسلام", "اسنپ‌شاپ", "تپسی‌شاپ", "معرفی مشتری",
                   "نمایشگاه", "تماس ورودی", "گوگل"]
DEFAULT_TAGS = [("فوری", "#dc2626"), ("سازمانی", "#2563eb"), ("هدیه", "#db2777"), ("مشتری قدیمی", "#16a34a"),
                ("اکسپرس", "#f59e0b")]


async def ensure_lookups(session):
    tid = current_tenant_id()
    if not (await session.execute(select(LostReason.id).where(LostReason.tenant_id == tid).limit(1))).first():
        for i, n in enumerate(DEFAULT_LOST_REASONS):
            session.add(LostReason(name=n, order=i))
    if not (await session.execute(select(Source.id).where(Source.tenant_id == tid).limit(1))).first():
        for i, n in enumerate(DEFAULT_SOURCES):
            session.add(Source(name=n, order=i))
    if not (await session.execute(select(Tag.id).where(Tag.tenant_id == tid).limit(1))).first():
        for n, c in DEFAULT_TAGS:
            session.add(Tag(name=n, color=c))
    await session.flush()
