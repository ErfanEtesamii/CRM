"""One-time, repeatable Didar migration (SPEC 10.6). Idempotent through legacy_didar_id: re-running updates, never duplicates.

Input is a list of row dicts (header -> value) from a Didar export (xlsx/csv through shared.io.read_table).
Header spellings vary between exports, so every field has aliases; unknown columns are ignored."""
import random
import re
from collections import defaultdict
from datetime import date, datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.base import utcnow
from app.core.context import Actor, set_actor
from app.shared import jalali
from app.shared.search import normalize_fa
from app.shared.sequences import set_floor

ALIASES = {
    "id": ["شناسه", "شناسه دیدار", "id", "Id", "کد دیدار"],
    "number": ["شماره", "کد", "شماره معامله", "کد معامله", "number"],
    "title": ["عنوان", "نام معامله", "title"],
    "first_name": ["نام", "first_name"], "last_name": ["نام خانوادگی", "last_name"],
    "name": ["نام شرکت", "نام", "name"],
    "mobile": ["موبایل", "شماره موبایل", "تلفن همراه", "mobile"], "email": ["ایمیل", "email"],
    "pipeline": ["کاریز", "قیف", "pipeline"], "stage": ["مرحله", "stage"], "status": ["وضعیت", "status"],
    "amount": ["مبلغ", "ارزش", "amount", "قیمت"], "person_id": ["شناسه شخص", "person_id"], "person": ["شخص", "مشتری"],
    "owner": ["مسئول", "مسئول معامله", "owner"], "description": ["توضیحات", "شرح", "description"],
    "created": ["تاریخ ثبت", "تاریخ ایجاد", "created"], "due": ["تاریخ", "موعد", "تاریخ فعالیت", "due"],
    "type": ["نوع", "نوع فعالیت", "type"], "done": ["انجام شده", "انجام‌شده", "done"], "result": ["نتیجه", "result"],
    "deal_id": ["شناسه معامله", "deal_id"], "code": ["کد محصول", "code"], "price": ["قیمت", "قیمت واحد", "price"],
    "closed": ["تاریخ بسته شدن", "closed"],
}
FA_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
WON = {"won", "برنده", "موفق", "برد", "won."}
LOST = {"lost", "بازنده", "ناموفق", "باخت", "از دست رفته"}
REF_RE = re.compile(r"شناسه یکتای هماهنگ[‌ ]?سازی\s*[:：]\s*([A-Za-z_0-9]+:[\w\-]+)")


def pick(row: dict, field: str):
    for a in ALIASES.get(field, [field]):
        for k in (a, a.strip()):
            if k in row and str(row[k]).strip() not in ("", "None", "nan"):
                return str(row[k]).strip()
    return None


def to_int(v) -> int:
    try:
        return int(round(float(str(v or "0").translate(FA_DIGITS).replace(",", "").replace("٬", ""))))
    except ValueError:
        return 0


def parse_date(v) -> datetime | None:
    if not v:
        return None
    s = str(v).translate(FA_DIGITS).strip()
    m = re.match(r"^(1[34]\d\d)[/\-](\d{1,2})[/\-](\d{1,2})(?:[ T](\d{1,2}):(\d{2}))?", s)
    if m:
        y, mo, d = (int(m.group(i)) for i in (1, 2, 3))
        day = jalali.from_jalali(y, mo, d)
        hh, mm = int(m.group(4) or 9), int(m.group(5) or 0)
        return datetime(day.year, day.month, day.day, hh, mm, tzinfo=jalali.TEHRAN).astimezone(timezone.utc)
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00").replace(" ", "T", 1))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


class Result(dict):
    def __init__(self):
        super().__init__(created=0, updated=0, skipped=0, errors=[])

    def err(self, i, msg):
        self["errors"].append({"row": i, "error": msg})


async def _by_legacy(session, model, legacy):
    return (await session.execute(select(model).where(model.legacy_didar_id == legacy))).scalars().first()


async def import_rows(session: AsyncSession, entity: str, rows: list[dict], *, user_map: dict | None = None) -> Result:
    """entity: companies | people | products | deals | cases | activities. Order matters: companies, people, products, deals, activities."""
    tok = set_actor(Actor(type="system", name="مهاجرت از دیدار"))
    res = Result()
    try:
        fn = {"companies": _companies, "people": _people, "products": _products, "deals": lambda s, r, res_, um: _items(s, r, res_, um, "deal"),
              "cases": lambda s, r, res_, um: _items(s, r, res_, um, "case"), "activities": _activities}[entity]
        await fn(session, rows, res, user_map or {})
    finally:
        tok.var.reset(tok)
    return res


async def _companies(session, rows, res, um):
    from app.modules.people import service as ps
    from app.modules.people.models import Company
    for i, r in enumerate(rows, 1):
        lid, name = pick(r, "id"), pick(r, "name")
        if not lid or not name:
            res["skipped"] += 1
            res.err(i, "شناسه یا نام شرکت خالی است")
            continue
        c = await _by_legacy(session, Company, lid)
        if c:
            c.name = name
            res["updated"] += 1
        else:
            c = await ps.create_company(session, name=name)
            c = c[0] if isinstance(c, tuple) else c
            c.legacy_didar_id = lid
            res["created"] += 1
    await session.flush()


async def _people(session, rows, res, um):
    from app.modules.people import service as ps
    from app.modules.people.models import Person
    for i, r in enumerate(rows, 1):
        lid = pick(r, "id")
        if not lid:
            res["skipped"] += 1
            res.err(i, "شناسه خالی است")
            continue
        first, last, mobile = pick(r, "first_name"), pick(r, "last_name"), pick(r, "mobile")
        p = await _by_legacy(session, Person, lid)
        if p:
            if first:
                p.first_name = first
            if last:
                p.last_name = last
            res["updated"] += 1
            continue
        phones = [ps.PhoneIn(mobile, "mobile", True, False)] if mobile else []
        p, _, _ = await ps.create_person(session, first_name=first, last_name=last, phones=phones, emails=[pick(r, "email")] if pick(r, "email") else [],
                                         source="import", force=True)
        if p.legacy_didar_id and p.legacy_didar_id != lid:
            res.err(i, f"شماره موبایل با شخص دیگری ({p.legacy_didar_id}) یکی است؛ ادغام دستی لازم است")
            res["skipped"] += 1
            continue
        p.legacy_didar_id = lid
        res["created"] += 1
    await session.flush()


async def _products(session, rows, res, um):
    from app.modules.billing import service as bsv
    from app.modules.billing.models import Product
    for i, r in enumerate(rows, 1):
        lid, title = pick(r, "id") or pick(r, "code"), pick(r, "title") or pick(r, "name")
        code = pick(r, "code") or lid
        if not lid or not title:
            res["skipped"] += 1
            res.err(i, "شناسه یا عنوان محصول خالی است")
            continue
        p = await _by_legacy(session, Product, lid) or (await session.execute(select(Product).where(Product.code == code))).scalars().first()
        if p:
            p.title, p.price, p.legacy_didar_id = title, to_int(pick(r, "price")) or p.price, lid
            res["updated"] += 1
        else:
            p = await bsv.create_product(session, {"code": code, "title": title, "price": to_int(pick(r, "price"))}, user=None)
            p.legacy_didar_id = lid
            res["created"] += 1
    await session.flush()


async def _items(session, rows, res, um, kind):
    from app.modules.people.models import Person
    from app.modules.pipelines.models import Pipeline, PipelineItem, Stage
    from app.modules.pipelines import service as pv
    pipes = {normalize_fa(p.name): p for p in (await session.execute(select(Pipeline).where(Pipeline.kind == kind))).scalars()}
    stages = defaultdict(dict)
    for s in (await session.execute(select(Stage))).scalars():
        stages[s.pipeline_id][normalize_fa(s.name)] = s
    maxnum = 0
    for i, r in enumerate(rows, 1):
        lid, title = pick(r, "id"), pick(r, "title")
        if not lid or not title:
            res["skipped"] += 1
            res.err(i, "شناسه یا عنوان خالی است")
            continue
        pl = pipes.get(normalize_fa(pick(r, "pipeline") or ""))
        st = stages.get(pl.id, {}).get(normalize_fa(pick(r, "stage") or "")) if pl else None
        if pl is None or st is None:
            res["skipped"] += 1
            res.err(i, f"کاریز/مرحله «{pick(r, 'pipeline')}/{pick(r, 'stage')}» در CRM نیست")
            continue
        person = None
        if pick(r, "person_id"):
            person = await _by_legacy(session, Person, pick(r, "person_id"))
        desc = pick(r, "description")
        m = REF_RE.search(desc or "")
        status = (pick(r, "status") or "").lower()
        number = to_int(pick(r, "number")) or None
        maxnum = max(maxnum, number or 0)
        item = await _by_legacy(session, PipelineItem, lid)
        owner = um.get(pick(r, "owner") or "")
        if item:
            item.title, item.description = title, desc
            item.amount = to_int(pick(r, "amount"))
            if person:
                item.person_id = person.id
            res["updated"] += 1
        else:
            item, _ = await pv.create_item(session, kind=kind, title=title, pipeline_id=pl.id, stage_id=st.id, owner_id=owner, user=None,
                                           person_id=person.id if person else None, amount=to_int(pick(r, "amount")) if kind == "deal" else None,
                                           description=desc)
            item.legacy_didar_id = lid
            if number:
                item.number = number
            res["created"] += 1
        if m and not item.external_ref:
            clash = (await session.execute(select(PipelineItem.id).where(PipelineItem.external_ref == m.group(1)))).first()
            if clash is None:
                item.external_ref = m.group(1)
        created = parse_date(pick(r, "created"))
        if created:
            item.created_at = created
        closed = parse_date(pick(r, "closed")) or created or utcnow()
        if status in WON and item.status != "won":
            item.status, item.won_at, item.closed_at = "won", closed, closed
        elif status in LOST and item.status != "lost":
            item.status, item.lost_at, item.closed_at = "lost", closed, closed
    await session.flush()
    if maxnum:
        await set_floor(session, kind, maxnum + 1)


async def _activities(session, rows, res, um):
    from app.modules.activities import service as av
    from app.modules.activities.models import Activity, ActivityType
    from app.modules.identity.models import User
    from app.modules.pipelines.models import PipelineItem
    types = {normalize_fa(t.name): t for t in (await session.execute(select(ActivityType))).scalars()}
    fallback_owner = (await session.execute(select(User.id).where(User.is_active.is_(True)).order_by(User.created_at).limit(1))).scalar_one()
    for i, r in enumerate(rows, 1):
        lid = pick(r, "id")
        t = types.get(normalize_fa(pick(r, "type") or ""))
        due = parse_date(pick(r, "due"))
        if not lid or t is None or due is None:
            res["skipped"] += 1
            res.err(i, "شناسه، نوع فعالیت یا تاریخ نامعتبر است")
            continue
        a = await _by_legacy(session, Activity, lid)
        done = (pick(r, "done") or "").lower() in ("1", "true", "بله", "انجام شده", "yes")
        if a:
            a.title, a.done = pick(r, "title") or a.title, done
            res["updated"] += 1
            continue
        item = await _by_legacy(session, PipelineItem, pick(r, "deal_id")) if pick(r, "deal_id") else None
        a = await av.create_activity(session, user=None, type_id=t.id, due_date=due.astimezone(jalali.TEHRAN).date(),
                                     title=pick(r, "title"), owner_id=um.get(pick(r, "owner") or "") or fallback_owner, done=done,
                                     result=pick(r, "result") if done else None, item_id=item.id if item else None,
                                     person_id=item.person_id if item else None, source="import")
        a.legacy_didar_id = lid
        res["created"] += 1
    await session.flush()


async def recover_external_refs(session) -> int:
    """SPEC 10.6.4: parse «شناسه یکتای هماهنگ‌سازی» from deal descriptions so the sync never re-creates old orders."""
    from app.modules.pipelines.models import PipelineItem
    n = 0
    for it in (await session.execute(select(PipelineItem).where(PipelineItem.external_ref.is_(None), PipelineItem.description.like("%هماهنگ%")))).scalars():
        m = REF_RE.search(it.description or "")
        if m and (await session.execute(select(PipelineItem.id).where(PipelineItem.external_ref == m.group(1)))).first() is None:
            it.external_ref = m.group(1)
            n += 1
    await session.flush()
    return n


# ---------------------------------------------------------------- verification report (SPEC 10.6.5)

async def verification_report(session, expected: dict | None = None, spot_rows: dict | None = None, seed: int = 1) -> dict:
    """expected: {"counts": {entity: n}, "open_deals": {"pipeline/stage": {"count": n, "amount": a}}} computed from the Didar export.
    Every difference is listed with its record; ok is True only when there are none."""
    from app.modules.activities.models import Activity
    from app.modules.people.models import Company, Person
    from app.modules.pipelines.models import Pipeline, PipelineItem, Stage
    from app.modules.billing.models import Product
    diffs: list[dict] = []
    counts = {}
    for name, model in (("companies", Company), ("people", Person), ("products", Product), ("deals", PipelineItem), ("activities", Activity)):
        q = select(func.count()).select_from(model).where(model.legacy_didar_id.is_not(None))
        if name == "deals":
            q = q.where(PipelineItem.kind == "deal")
        counts[name] = (await session.execute(q)).scalar_one()
    open_rows = (await session.execute(
        select(Pipeline.name, Stage.name, func.count(), func.coalesce(func.sum(PipelineItem.amount), 0))
        .join(Stage, Stage.id == PipelineItem.stage_id).join(Pipeline, Pipeline.id == PipelineItem.pipeline_id)
        .where(PipelineItem.legacy_didar_id.is_not(None), PipelineItem.status == "open", PipelineItem.kind == "deal")
        .group_by(Pipeline.name, Stage.name))).all()
    open_deals = {f"{p}/{s}": {"count": c, "amount": int(a)} for p, s, c, a in open_rows}
    monthly = defaultdict(lambda: {"won": [0, 0], "lost": [0, 0]})
    for st, at, amt in (await session.execute(select(PipelineItem.status, PipelineItem.closed_at, PipelineItem.amount).where(
            PipelineItem.legacy_didar_id.is_not(None), PipelineItem.status.in_(("won", "lost"))))).all():
        if at is None:
            continue
        jd = jalali.to_jalali(at.astimezone(jalali.TEHRAN).date())
        jy, jm = jd.year, jd.month
        monthly[f"{jy}-{jm:02d}"][st][0] += 1
        monthly[f"{jy}-{jm:02d}"][st][1] += int(amt or 0)
    acts = defaultdict(lambda: {"planned": 0, "done": 0})
    for owner, done, n in (await session.execute(select(Activity.owner_id, Activity.done, func.count()).where(
            Activity.legacy_didar_id.is_not(None), Activity.deleted_at.is_(None)).group_by(Activity.owner_id, Activity.done))).all():
        acts[str(owner)]["done" if done else "planned"] = n
    if expected:
        for k, v in (expected.get("counts") or {}).items():
            if counts.get(k) != v:
                diffs.append({"kind": "count", "entity": k, "expected": v, "actual": counts.get(k)})
        for k, v in (expected.get("open_deals") or {}).items():
            if open_deals.get(k) != v:
                diffs.append({"kind": "open_deals", "key": k, "expected": v, "actual": open_deals.get(k)})
    spot = []
    if spot_rows:
        from app.modules.pipelines.models import PipelineItem as PI
        rows = [r for r in spot_rows.get("deals", []) if pick(r, "id")]
        random.Random(seed).shuffle(rows)
        for r in rows[:30]:
            it = await _by_legacy(session, PI, pick(r, "id"))
            if it is None:
                diffs.append({"kind": "missing", "entity": "deal", "legacy_id": pick(r, "id")})
                continue
            bad = [f for f, ok in (("title", it.title == pick(r, "title")), ("amount", int(it.amount or 0) == to_int(pick(r, "amount")))) if not ok]
            spot.append({"legacy_id": pick(r, "id"), "checked": ["title", "amount"], "mismatch": bad})
            if bad:
                diffs.append({"kind": "field", "entity": "deal", "legacy_id": pick(r, "id"), "fields": bad})
    return {"counts": counts, "open_deals": open_deals, "closed_by_month": {k: {"won": v["won"], "lost": v["lost"]} for k, v in sorted(monthly.items())},
            "activities_by_user": acts, "spot_check": spot, "differences": diffs, "ok": not diffs}
