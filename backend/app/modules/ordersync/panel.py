"""Read models and helpers behind the «اتوماسیون سفارشات» page: dashboard, order list, today's follow-ups,
source health, bot test / chat discovery and manual orders.

An "order" is a deal whose external_ref is "<source>:<order id>" (the engine, the webhook and manual entry)."""
import asyncio
import json
import os
import re
import time as _time
import uuid
from datetime import datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.base import utcnow
from app.core.config import get_settings
from app.core.context import current_tenant_id
from app.core.deps import db, require
from app.core.secrets import decrypt_json
from app.modules.activities.models import Activity
from app.modules.ordersync import bootstrap, service, webhook
from app.modules.ordersync.catalog import PROVIDERS, missing_fields
from app.modules.ordersync.runner import data_dir
from app.modules.people.models import Address, ContactPhone, Person
from app.modules.pipelines.models import DealLine, PipelineItem, Stage

router = APIRouter(prefix="/ordersync", tags=["ordersync"])
ADMIN = require("settings.manage")
MANUAL_SOURCE = "manual"
LABELS = {"tapsishop": "تپسی‌شاپ", "digikala": "دیجی‌کالا", "digikala2": "دیجی‌کالا (فروشگاه دوم)",
          "digikala_warehouse": "انبار دیجی‌کالا", "basalam": "باسلام", "snappshop": "اسنپ‌شاپ",
          "snappshop2": "اسنپ‌شاپ (حساب دوم)", "farazhonar": "سایت", MANUAL_SOURCE: "ثبت دستی"}


def _bad(message, status=400):
    return HTTPException(status, detail={"code": "invalid", "message": message})


def _source_col():
    return func.split_part(PipelineItem.external_ref, ":", 1)


def _orders_where():
    return (PipelineItem.tenant_id == current_tenant_id(), PipelineItem.kind == "deal",
            PipelineItem.external_ref.like("%:%"), PipelineItem.deleted_at.is_(None))


def _tz() -> ZoneInfo:
    return ZoneInfo(get_settings().timezone)


def _day_start(days_ago: int = 0) -> datetime:
    today = datetime.now(_tz()).date()
    return datetime.combine(today - timedelta(days=days_ago), time.min, _tz())


async def _stages(session) -> list[Stage]:
    ids = await bootstrap.ensure(session)
    rows = await session.execute(select(Stage).where(
        Stage.pipeline_id == uuid.UUID(ids["DIDAR_PIPELINE_ID"])).order_by(Stage.order))
    return list(rows.scalars())


@router.get("/dashboard")
async def dashboard(days: int = Query(30, ge=7, le=365), user=Depends(ADMIN), session: AsyncSession = Depends(db)):
    since = _day_start(days - 1)
    rows = (await session.execute(select(
        PipelineItem.id, PipelineItem.created_at, _source_col(), PipelineItem.amount, PipelineItem.status)
        .where(*_orders_where(), PipelineItem.created_at >= since - timedelta(days=days)))).all()
    current = [r for r in rows if r[1] >= since]
    previous = [r for r in rows if r[1] < since]

    def total(items):
        sold = [r for r in items if r[4] != "lost"]
        revenue = sum(r[3] or 0 for r in sold)
        return {"orders": len(items), "revenue": revenue, "average": revenue // len(sold) if sold else 0,
                "lost": len(items) - len(sold)}

    today = _day_start()
    daily = {(since + timedelta(days=i)).date().isoformat(): {"sources": {}, "revenue": 0} for i in range(days)}
    by_source: dict[str, dict] = {}
    for _id, created, source, amount, status in current:
        day = daily.get(created.astimezone(_tz()).date().isoformat())
        entry = by_source.setdefault(source, {"source": source, "label": LABELS.get(source, source),
                                              "count": 0, "revenue": 0})
        entry["count"] += 1
        if status != "lost":
            entry["revenue"] += amount or 0
        if day is not None:
            day["sources"][source] = day["sources"].get(source, 0) + 1
            day["revenue"] += (amount or 0) if status != "lost" else 0

    stages = await _stages(session)
    per_stage = {sid: (n, amount) for sid, n, amount in await session.execute(select(
        PipelineItem.stage_id, func.count(), func.coalesce(func.sum(PipelineItem.amount), 0))
        .where(*_orders_where(), PipelineItem.status == "open").group_by(PipelineItem.stage_id))}

    ids = [r[0] for r in current if r[4] != "lost"]
    products, cities = [], []
    if ids:
        products = [{"title": t, "qty": float(q), "amount": int(a)} for t, q, a in await session.execute(
            select(DealLine.title_snapshot, func.sum(DealLine.qty), func.sum(DealLine.line_total))
            .where(DealLine.item_id.in_(ids)).group_by(DealLine.title_snapshot)
            .order_by(func.sum(DealLine.qty).desc()).limit(8))]
        cities = [{"city": c, "count": n} for c, n in await session.execute(
            select(Address.city, func.count(func.distinct(PipelineItem.id)))
            .join(PipelineItem, (PipelineItem.person_id == Address.owner_id) & (Address.owner_type == "person"))
            .where(PipelineItem.id.in_(ids), Address.city.is_not(None)).group_by(Address.city)
            .order_by(func.count(func.distinct(PipelineItem.id)).desc()).limit(8))]

    now = utcnow()
    open_tasks = (await session.execute(select(Activity.due_at).join(PipelineItem, PipelineItem.id == Activity.item_id)
                  .where(*_orders_where(), Activity.done.is_(False), Activity.deleted_at.is_(None),
                         Activity.due_at < today + timedelta(days=1)))).scalars().all()
    out = {"days": days, "today": total([r for r in current if r[1] >= today]), "period": total(current),
           "previous": total(previous),
           "daily": [{"date": d, **v} for d, v in daily.items()],
           "sources": sorted(by_source.values(), key=lambda s: -s["count"]),
           "stages": [{"id": str(s.id), "name": s.name, "count": per_stage.get(s.id, (0, 0))[0],
                       "amount": int(per_stage.get(s.id, (0, 0))[1])} for s in stages],
           "products": products, "cities": cities,
           "followups": {"overdue": sum(1 for d in open_tasks if d < now),
                         "today": sum(1 for d in open_tasks if d >= now)}}
    await session.commit()
    return out


async def _people_of(session, person_ids: set) -> dict:
    if not person_ids:
        return {}
    out = {p.id: {"id": str(p.id), "name": p.display_name, "phone": "", "city": ""} for p in (await session.execute(
        select(Person).where(Person.id.in_(person_ids)))).scalars()}
    for phone in (await session.execute(select(ContactPhone).where(
            ContactPhone.owner_type == "person", ContactPhone.owner_id.in_(person_ids))
            .order_by(ContactPhone.is_primary.desc()))).scalars():
        if phone.owner_id in out and not out[phone.owner_id]["phone"]:
            out[phone.owner_id]["phone"] = phone.number_raw
    for owner_id, city in await session.execute(select(Address.owner_id, Address.city).where(
            Address.owner_type == "person", Address.owner_id.in_(person_ids), Address.city.is_not(None))):
        if owner_id in out and not out[owner_id]["city"]:
            out[owner_id]["city"] = city
    return out


@router.get("/orders")
async def orders(q: str = "", source: str = "", stage: uuid.UUID | None = None, status: str = "",
                 days: int = Query(0, ge=0, le=3650), page: int = Query(1, ge=1),
                 size: int = Query(25, ge=1, le=2000), user=Depends(ADMIN), session: AsyncSession = Depends(db)):
    where = list(_orders_where())
    if source:
        where.append(_source_col() == source)
    if stage:
        where.append(PipelineItem.stage_id == stage)
    if status in ("open", "won", "lost"):
        where.append(PipelineItem.status == status)
    if days:
        where.append(PipelineItem.created_at >= _day_start(days - 1))
    if q := q.strip():
        from app.shared.search import normalize_fa, normalize_phone
        like = "%" + re.sub(r"([%_\\])", r"\\\1", normalize_fa(q)) + "%"
        raw = "%" + re.sub(r"([%_\\])", r"\\\1", q) + "%"
        matches = [PipelineItem.title.ilike(raw), PipelineItem.title.ilike(like), PipelineItem.external_ref.ilike(raw)]
        digits = normalize_phone(q)
        if digits and len(digits) >= 4:
            matches.append(PipelineItem.person_id.in_(select(ContactPhone.owner_id).where(
                ContactPhone.owner_type == "person", ContactPhone.number_norm.like(f"%{digits.lstrip('0')}%"))))
        where.append(or_(*matches))
    total, amount = (await session.execute(select(
        func.count(), func.coalesce(func.sum(PipelineItem.amount), 0)).where(*where))).one()
    items = list((await session.execute(select(PipelineItem).where(*where)
                  .order_by(PipelineItem.created_at.desc(), PipelineItem.number.desc())
                  .offset((page - 1) * size).limit(size))).scalars())
    ids = [i.id for i in items]
    people = await _people_of(session, {i.person_id for i in items if i.person_id})
    lines: dict = {}
    pending: dict = {}
    if ids:
        for item_id, title, qty in await session.execute(select(
                DealLine.item_id, DealLine.title_snapshot, DealLine.qty).where(DealLine.item_id.in_(ids))
                .order_by(DealLine.order)):
            lines.setdefault(item_id, []).append({"title": title, "qty": float(qty)})
        pending = {i: n for i, n in await session.execute(select(Activity.item_id, func.count()).where(
            Activity.item_id.in_(ids), Activity.done.is_(False), Activity.deleted_at.is_(None))
            .group_by(Activity.item_id))}
    stages = await _stages(session)
    out = []
    for i in items:
        src, _, order_id = (i.external_ref or "").partition(":")
        out.append({"id": str(i.id), "number": i.number, "version": i.version, "title": i.title, "source": src,
                    "source_label": LABELS.get(src, src), "order_id": order_id, "amount": i.amount,
                    "status": i.status, "stage_id": str(i.stage_id), "created_at": i.created_at.isoformat(),
                    "person": people.get(i.person_id), "lines": lines.get(i.id, []),
                    "pending": pending.get(i.id, 0)})
    await session.commit()
    return {"items": out, "total": total, "amount": int(amount), "page": page, "size": size,
            "stages": [{"id": str(s.id), "name": s.name} for s in stages]}


@router.get("/followups")
async def followups(user=Depends(ADMIN), session: AsyncSession = Depends(db)):
    """Open follow-ups of orders that are due up to the end of today."""
    rows = (await session.execute(select(Activity, PipelineItem).join(PipelineItem, PipelineItem.id == Activity.item_id)
            .where(*_orders_where(), Activity.done.is_(False), Activity.deleted_at.is_(None),
                   Activity.due_at < _day_start() + timedelta(days=1))
            .order_by(Activity.due_at).limit(200))).all()
    people = await _people_of(session, {i.person_id for _, i in rows if i.person_id})
    now = utcnow()
    return [{"id": str(a.id), "title": a.title, "due_at": a.due_at.isoformat(), "overdue": a.due_at < now,
             "requires_result": a.requires_result, "item_id": str(i.id), "item_title": i.title,
             "source_label": LABELS.get(i.external_ref.split(":")[0], i.external_ref.split(":")[0]),
             "person": people.get(i.person_id)} for a, i in rows]


@router.get("/sources")
async def sources(user=Depends(ADMIN), session: AsyncSession = Depends(db)):
    """One health card per marketplace: connection state, last order and the last error in the engine log."""
    connections = await service.connections(session)
    row = await bootstrap.state_row(session)
    log_lines = (row.log_tail or "").splitlines()
    column = _source_col()      # one object: SELECT and GROUP BY must render the same bound parameters
    stats = {s: (n, at) for s, n, at in await session.execute(select(
        column, func.count(), func.max(PipelineItem.created_at)).where(*_orders_where()).group_by(column))}
    out = []
    for provider, spec in PROVIDERS.items():
        source = spec["source"]
        if not source:
            continue
        conn = connections.get(provider)
        config = decrypt_json(conn.config_enc) if conn else {}
        word = re.compile(rf"(?<![A-Za-z0-9_]){re.escape(source)}(?![A-Za-z0-9_])")
        error = next((line for line in reversed(log_lines) if "| ERROR" in line and word.search(line)), "")
        count, last = stats.get(source, (0, None))
        out.append({"source": source, "title": spec["title"], "enabled": bool(conn and conn.enabled),
                    "missing": missing_fields(provider, config), "count": count,
                    "last_at": last.isoformat() if last else None, "last_error": error[:400]})
    await session.commit()
    return out


# ---------------- messenger helpers ----------------

async def _messenger(session, channel: str) -> tuple[dict, str]:
    if channel not in ("telegram", "bale"):
        raise _bad("پیام‌رسان ناشناخته", 404)
    cfg = (await service.settings_of(session))[channel]
    if not cfg["token"]:
        raise _bad("اول توکن ربات را ذخیره کنید")
    settings = get_settings()
    base = settings.telegram_api_base if channel == "telegram" else settings.bale_api_base
    return cfg, f"{base.rstrip('/')}/bot{cfg['token'].strip()}"


async def _bot_call(url: str, method: str, **params) -> dict:
    # the URL holds the token: never put the exception text into a response or a log
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.post(f"{url}/{method}", json=params)
        body = response.json()
    except (httpx.HTTPError, ValueError):
        raise _bad("به سرور پیام‌رسان وصل نشد. اینترنت سرور یا پروکسی را بررسی کنید.", 502) from None
    if not body.get("ok"):
        raise _bad(f"پیام‌رسان رد کرد: {str(body.get('description') or response.status_code)[:200]}")
    return body


@router.post("/bots/{channel}/test")
async def bot_test(channel: str, user=Depends(ADMIN), session: AsyncSession = Depends(db)):
    cfg, url = await _messenger(session, channel)
    if not cfg["chats"]:
        raise _bad("اول دست‌کم یک شناسه چت را ذخیره کنید")
    results = []
    for chat in cfg["chats"]:
        try:
            await _bot_call(url, "sendMessage", chat_id=chat["id"],
                            text="✅ پیام آزمایشی از «اتوماسیون سفارشات». اتصال برقرار است.")
            results.append({"id": chat["id"], "name": chat["name"], "ok": True, "error": ""})
        except HTTPException as e:
            results.append({"id": chat["id"], "name": chat["name"], "ok": False, "error": e.detail["message"]})
    return {"results": results}


@router.get("/bots/{channel}/chats")
async def bot_chats(channel: str, user=Depends(ADMIN), session: AsyncSession = Depends(db)):
    """Chats that recently wrote to the bot, so nobody has to look up numeric ids by hand."""
    _, url = await _messenger(session, channel)
    if (await bootstrap.state_row(session)).enabled:
        raise _bad("برای یافتن شناسه‌ها اول اتوماسیون را متوقف کنید؛ موتور در حال خواندن پیام‌های ربات است.", 409)
    body = await _bot_call(url, "getUpdates", timeout=0)
    found = {}
    for update in body.get("result") or []:
        message = update.get("message") or (update.get("callback_query") or {}).get("message") or {}
        chat = message.get("chat") or {}
        if chat.get("id") is not None:
            name = chat.get("title") or " ".join(filter(None, [chat.get("first_name"), chat.get("last_name")]))
            found[str(chat["id"])] = name or chat.get("username") or ""
    return [{"id": i, "name": n} for i, n in found.items()]


# ---------------- the bot's SMS panel, inside the CRM ----------------

SMS_ACTIONS = {"start": "send", "cancel": "send", "demo": "demo", "approve": "names", "edit": "edit",
               "retry": "retry", "test": "test", "clear": "clear"}


def _panel_dir() -> Path:
    return data_dir() / "panel"


def _read_state() -> dict | None:
    try:
        return json.loads((_panel_dir() / "state.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _live(state: dict | None) -> bool:
    return bool(state and _time.time() - state.get("at", 0) < 30)


@router.get("/sms")
async def sms_panel(user=Depends(ADMIN), session: AsyncSession = Depends(db)):
    cfg = (await service.settings_of(session))["customer_sms"]
    await session.commit()
    state = _read_state()
    return {"live": _live(state), "configured": bool(cfg["enabled"]), "hidden": cfg["hidden_buttons"], "state": state}


class SmsCommand(BaseModel):
    rowid: int | None = None
    all: bool = False
    name: str = Field(default="", max_length=100)
    phone: str = Field(default="", max_length=20)
    ip: str = Field(default="", max_length=40)
    cloud: bool = False
    override_quiet: bool = False


@router.post("/sms/{action}")
async def sms_command(action: str, body: SmsCommand, user=Depends(ADMIN), session: AsyncSession = Depends(db)):
    """Hand one button press to the engine and wait briefly for its answer."""
    if action not in SMS_ACTIONS:
        raise _bad("دستور ناشناخته", 404)
    cfg = (await service.settings_of(session))["customer_sms"]
    await session.commit()
    if SMS_ACTIONS[action] in cfg["hidden_buttons"]:
        raise _bad("این قابلیت در تنظیمات غیرفعال شده است", 403)
    if not _live(_read_state()):
        raise _bad("موتور سفارش‌ها در حال اجرا نیست؛ اول «اتوماسیون سفارشات» را شروع کنید", 409)
    command_id = uuid.uuid4().hex
    inbox = _panel_dir() / "inbox"
    inbox.mkdir(parents=True, exist_ok=True)
    temp = inbox / f"{command_id}.tmp"
    temp.write_text(json.dumps({"id": command_id, "action": action, "at": _time.time(),
                                "args": body.model_dump()}, ensure_ascii=False), encoding="utf-8")
    os.replace(temp, inbox / f"{command_id}.json")
    for _ in range(40):
        await asyncio.sleep(0.3)
        for result in (_read_state() or {}).get("results", []):
            if result["id"] == command_id:
                if not result["ok"]:
                    raise _bad(result["message"])
                return {"message": result["message"]}
    return {"message": "دستور فرستاده شد؛ نتیجه تا چند ثانیه دیگر در همین صفحه می‌آید"}


# ---------------- manual order ----------------

class ManualOrder(BaseModel):
    customer: webhook.Customer
    items: list[webhook.Item] = Field(min_length=1, max_length=50)
    price_unit: str = Field(default="toman", pattern="^(rial|toman)$")


@router.post("/orders/manual", status_code=201)
async def manual_order(body: ManualOrder, user=Depends(ADMIN), session: AsyncSession = Depends(db)):
    """A phone / Instagram / in-person order, stored like every other order."""
    if not body.customer.name.strip() and not body.customer.phone.strip():
        raise _bad("نام یا شماره‌ی مشتری لازم است")
    order_id = datetime.now(_tz()).strftime("%y%m%d") + "-" + uuid.uuid4().hex[:6]
    out = await webhook.store(session, webhook.Order(
        source=MANUAL_SOURCE, source_label=LABELS[MANUAL_SOURCE], order_id=order_id,
        price_unit=body.price_unit, customer=body.customer, items=body.items))
    await session.commit()
    return out
