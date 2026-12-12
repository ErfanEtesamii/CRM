"""Part 7 / 12.5 — Telegram and Bale bots: account linking, commands, inline buttons, group channels,
important notifications, reminders, morning digest, nightly manager summary, SMS batch control.
All HTTP goes through `HTTP` (tests replace it); nothing here ever calls the network on import."""
from datetime import datetime, timedelta
import hashlib
import ipaddress
import logging
import re
import secrets
import uuid

import httpx
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.core.base import utcnow
from app.core.config import get_settings
from app.core.context import current_tenant_id
from app.core.events import subscribe
from app.modules.bots.models import BotChannel, BotCounter, BotDedupe, BotLinkCode, BotState, TOPICS, TRANSPORTS
from app.modules.identity.models import User
from app.modules.activities.service import Validation
from app.modules.identity.service import Conflict
from app.shared import jalali

log = logging.getLogger(__name__)
CODE_TTL = timedelta(minutes=15)
ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


async def default_http(url: str, payload: dict) -> tuple[int, dict]:
    try:
        async with httpx.AsyncClient(timeout=15) as c:
            r = await c.post(url, json=payload)
        return r.status_code, (r.json() if r.content else {})
    except (httpx.HTTPError, ValueError):
        return 0, {}


HTTP = default_http          # tests replace this


# ---------------------------------------------------------------- transports

def _cfg(transport: str) -> tuple[str, str]:
    s = get_settings()
    return (s.telegram_bot_token, s.telegram_api_base) if transport == "telegram" else (s.bale_bot_token, s.bale_api_base)


def configured(transport: str) -> bool:
    return bool(_cfg(transport)[0])


async def call(transport: str, method: str, payload: dict) -> dict | None:
    token, base = _cfg(transport)
    if not token:
        return None
    code, data = await HTTP(f"{base}/bot{token}/{method}", payload)
    return data if code == 200 and data.get("ok", True) else None


def keyboard(buttons: list[list[tuple[str, str]]] | None) -> dict | None:
    return {"inline_keyboard": [[{"text": t, "callback_data": d} for t, d in row] for row in buttons]} if buttons else None


async def send(transport: str, chat_id, text: str, buttons=None) -> bool:
    payload = {"chat_id": str(chat_id), "text": text[:4000]}
    if buttons:
        payload["reply_markup"] = keyboard(buttons)
    return await call(transport, "sendMessage", payload) is not None


def chat_of(user: User, transport: str) -> str | None:
    return user.telegram_chat_id if transport == "telegram" else user.bale_chat_id


async def push_to_user(session, user: User, text: str, transports=None, buttons=None) -> list[str]:
    sent = []
    for t in transports or list(TRANSPORTS):
        chat = chat_of(user, t)
        if chat and configured(t) and await send(t, chat, text, buttons):
            sent.append(t)
    return sent


async def broadcast(session, topic: str, text: str, buttons=None) -> int:
    n = 0
    for ch in (await session.execute(select(BotChannel).where(
            BotChannel.tenant_id == current_tenant_id(), BotChannel.active.is_(True),
            BotChannel.topics.any(topic)))).scalars():
        if configured(ch.transport) and await send(ch.transport, ch.chat_id, text, buttons):
            n += 1
    return n


# ---------------------------------------------------------------- account linking

def _hash(code: str) -> str:
    return hashlib.sha256(code.strip().upper().encode()).hexdigest()


async def create_link_code(session, user: User, transport: str) -> dict:
    if transport not in TRANSPORTS:
        raise Validation("پیام‌رسان نامعتبر است")
    code = "".join(secrets.choice(ALPHABET) for _ in range(8))
    session.add(BotLinkCode(user_id=user.id, transport=transport, code_hash=_hash(code),
                            expires_at=utcnow() + CODE_TTL))
    await session.flush()
    return {"code": code, "expires_in": int(CODE_TTL.total_seconds()), "transport": transport}


async def consume_link_code(session, transport: str, chat_id: str, code: str) -> User | None:
    row = (await session.execute(select(BotLinkCode).where(
        BotLinkCode.code_hash == _hash(code), BotLinkCode.transport == transport, BotLinkCode.used_at.is_(None),
        BotLinkCode.expires_at > utcnow()).with_for_update())).scalar_one_or_none()
    if row is None:
        return None
    row.used_at = utcnow()
    user = await session.get(User, row.user_id)
    if user is None or not user.is_active:
        return None
    setattr(user, "telegram_chat_id" if transport == "telegram" else "bale_chat_id", str(chat_id))
    await session.flush()
    return user


async def unlink(session, user: User, transport: str):
    setattr(user, "telegram_chat_id" if transport == "telegram" else "bale_chat_id", None)
    await session.flush()


async def user_by_chat(session, transport: str, chat_id) -> User | None:
    col = User.telegram_chat_id if transport == "telegram" else User.bale_chat_id
    u = (await session.execute(select(User).where(col == str(chat_id), User.tenant_id == current_tenant_id()))
         ).scalar_one_or_none()
    return u if u is not None and u.is_active else None


# ---------------------------------------------------------------- data for commands

def _fa(n) -> str:
    return jalali.fa_digits(n)


async def _my_activities(session, user: User, mode: str):
    from app.modules.activities.models import Activity
    q = select(Activity).where(Activity.owner_id == user.id, Activity.done.is_(False), Activity.deleted_at.is_(None),
                               Activity.tenant_id == current_tenant_id())
    now = utcnow()
    if mode == "today":
        q = q.where(Activity.due_date == jalali.tehran_today())
    else:
        q = q.where(Activity.due_at < now)
    return (await session.execute(q.order_by(Activity.due_at).limit(8))).scalars().all()


async def _items_without_activity(session, user: User):
    from app.modules.pipelines.models import PipelineItem
    return (await session.execute(select(PipelineItem).where(
        PipelineItem.owner_id == user.id, PipelineItem.status == "open", PipelineItem.deleted_at.is_(None),
        PipelineItem.has_next_activity.is_(False), PipelineItem.tenant_id == current_tenant_id())
        .order_by(PipelineItem.created_at.desc()).limit(8))).scalars().all()


def _act_line(a) -> str:
    when = jalali.format_jalali_date(a.due_date) + (f" {a.due_time.strftime('%H:%M')}" if a.due_time else "")
    return f"• {a.title} — {_fa(when)}"


def _act_buttons(acts) -> list[list[tuple[str, str]]]:
    rows = []
    for i, a in enumerate(acts, 1):
        rows.append([(f"✔ {_fa(i)}", f"act:done:{a.id}"), ("⏰ ۱ساعت", f"act:1h:{a.id}"), ("⏰ فردا", f"act:1d:{a.id}")])
    return rows


async def build_digest(session, user: User) -> tuple[str, list]:
    today, overdue, idle = (await _my_activities(session, user, "today"), await _my_activities(session, user, "overdue"),
                            await _items_without_activity(session, user))
    lines = [f"☀️ صبح بخیر {user.full_name}", f"امروز: {_fa(len(today))} فعالیت", f"عقب‌افتاده: {_fa(len(overdue))}",
             f"بدون فعالیت بعدی: {_fa(len(idle))}"]
    if today:
        lines += ["", "فعالیت‌های امروز:", *[_act_line(a) for a in today]]
    return "\n".join(lines), _act_buttons(today)


async def send_morning_digests(session) -> int:
    n = 0
    for u in (await session.execute(select(User).where(User.tenant_id == current_tenant_id(), User.is_active.is_(True)))
              ).scalars():
        if (u.telegram_chat_id or u.bale_chat_id) and (u.settings or {}).get("bot_digest", True):
            text, btn = await build_digest(session, u)
            n += bool(await push_to_user(session, u, text, buttons=btn))
    return n


async def build_manager_summary(session, day=None) -> str:
    from app.modules.activities.models import Activity
    from app.modules.pipelines.models import LostReason, PipelineItem
    day = day or jalali.tehran_today()
    start, end = jalali.local_range_utc(day, day)
    tid = current_tenant_id()
    base = [PipelineItem.tenant_id == tid, PipelineItem.kind == "deal", PipelineItem.deleted_at.is_(None)]
    new = (await session.execute(select(func.count()).where(*base, PipelineItem.created_at >= start,
                                                             PipelineItem.created_at < end))).scalar_one()
    won = (await session.execute(select(func.count(), func.coalesce(func.sum(PipelineItem.amount), 0)).where(
        *base, PipelineItem.status == "won", PipelineItem.closed_at >= start, PipelineItem.closed_at < end))).one()
    lost = (await session.execute(select(func.count()).where(
        *base, PipelineItem.status == "lost", PipelineItem.closed_at >= start, PipelineItem.closed_at < end))).scalar_one()
    overdue = (await session.execute(select(User.full_name, func.count()).join(Activity, Activity.owner_id == User.id)
                                     .where(Activity.tenant_id == tid, Activity.done.is_(False),
                                            Activity.deleted_at.is_(None), Activity.due_at < utcnow())
                                     .group_by(User.full_name).order_by(func.count().desc()).limit(5))).all()
    return "\n".join([f"📊 خلاصه امروز ({_fa(jalali.format_jalali_date(day))})", f"معامله جدید: {_fa(new)}",
                      f"موفق: {_fa(won[0])} — مبلغ {_fa(f'{int(won[1]):,}')}", f"ناموفق: {_fa(lost)}",
                      *(["", "فعالیت عقب‌افتاده:"] + [f"• {n}: {_fa(c)}" for n, c in overdue] if overdue else [])])


async def send_manager_summary(session) -> int:
    return await broadcast(session, "manager_summary", await build_manager_summary(session))


# ---------------------------------------------------------------- update handling

HELP = ("دستورها:\n/today — فعالیت‌های امروز\n/overdue — عقب‌افتاده‌ها\n/noactivity — معامله‌های بدون فعالیت\n"
        "/sms — دسته‌های پیامک\n/unlink — قطع اتصال\n/help")
ALIASES = {"امروز": "today", "عقب‌افتاده": "overdue", "بدون فعالیت": "noactivity", "پیامک": "sms", "راهنما": "help"}


async def _seen(session, key: str) -> bool:
    r = await session.execute(pg_insert(BotDedupe).values(tenant_id=current_tenant_id(), key=key)
                              .on_conflict_do_nothing().returning(BotDedupe.key))
    return r.scalar_one_or_none() is None


async def handle_update(session, transport: str, update: dict) -> bool:
    """One Telegram/Bale update. Returns False when it was a duplicate. Users only ever see their own data."""
    uid = update.get("update_id")
    if uid is not None and await _seen(session, f"upd:{transport}:{uid}"):
        return False
    if update.get("callback_query"):
        cq = update["callback_query"]
        chat = str((cq.get("message") or {}).get("chat", {}).get("id") or cq.get("from", {}).get("id"))
        await _on_callback(session, transport, chat, cq)
        return True
    msg = update.get("message") or {}
    chat = str((msg.get("chat") or {}).get("id") or "")
    text = (msg.get("text") or "").strip()
    if not chat or not text:
        return True
    await _on_text(session, transport, chat, text)
    return True


async def _on_text(session, transport: str, chat: str, text: str):
    user = await user_by_chat(session, transport, chat)
    m = re.match(r"^/(start|link)(?:@\w+)?\s*(\S*)", text)
    if m:
        code = m.group(2)
        if user is not None:
            await send(transport, chat, f"سلام {user.full_name}، حساب شما از قبل وصل است.\n{HELP}")
            return
        linked = await consume_link_code(session, transport, chat, code) if code else None
        await send(transport, chat, f"✅ حساب {linked.full_name} وصل شد.\n{HELP}" if linked else
                   "کد معتبر نیست. در برنامه از «تنظیمات ← ربات‌ها» یک کد بگیرید و بفرستید: /start کد")
        return
    if user is None:
        await send(transport, chat, "این گفتگو به حسابی وصل نیست. /start کد")
        return
    st = await session.get(BotState, (transport, chat))
    if st is not None and not text.startswith("/"):
        await _on_state(session, transport, chat, user, st, text)
        return
    cmd = text.lstrip("/").split("@")[0].split()[0] if text.strip() else ""
    cmd = ALIASES.get(text.strip(), cmd)
    if cmd in ("today", "overdue"):
        acts = await _my_activities(session, user, cmd)
        head = "فعالیت‌های امروز" if cmd == "today" else "فعالیت‌های عقب‌افتاده"
        await send(transport, chat, f"{head}:\n" + ("\n".join(_act_line(a) for a in acts) if acts else "چیزی نیست 🎉"),
                   _act_buttons(acts))
    elif cmd == "noactivity":
        items = await _items_without_activity(session, user)
        await send(transport, chat, "بدون فعالیت بعدی:\n" + ("\n".join(f"• {i.title}" for i in items) if items else "همه فعالیت دارند 👌"))
    elif cmd == "sms":
        await _sms_menu(session, transport, chat, user)
    elif cmd == "unlink":
        await unlink(session, user, transport)
        await send(transport, chat, "اتصال قطع شد.")
    else:
        await send(transport, chat, HELP)


async def _on_callback(session, transport: str, chat: str, cq: dict):
    from app.modules.activities import service as act_svc
    from app.modules.activities.models import Activity
    user = await user_by_chat(session, transport, chat)
    await call(transport, "answerCallbackQuery", {"callback_query_id": cq.get("id")})
    if user is None:
        return
    parts = (cq.get("data") or "").split(":")
    try:
        if parts[0] == "act" and len(parts) == 3:
            a = await session.get(Activity, uuid.UUID(parts[2]))
            if a is None or a.deleted_at is not None or a.owner_id != user.id:
                await send(transport, chat, "این فعالیت برای شما نیست یا پاک شده است.")
                return
            if parts[1] == "done":
                await act_svc.complete(session, a, user=user)
                await send(transport, chat, f"✔ «{a.title}» انجام شد.")
            else:
                await act_svc.postpone(session, a, parts[1], user=user)
                await send(transport, chat, f"⏰ «{a.title}» به {_fa(jalali.format_jalali_date(a.due_date))} موکول شد.")
        elif parts[0] == "sms" and len(parts) == 3:
            await _sms_action(session, transport, chat, user, parts[1], uuid.UUID(parts[2]))
    except (Validation, Conflict) as e:
        await send(transport, chat, f"⚠️ {e}")
    except Exception as e:                                    # noqa: BLE001 - permission errors etc.
        await send(transport, chat, "⚠️ اجازه این کار را ندارید." if e.__class__.__name__ == "Forbidden" else "⚠️ انجام نشد.")


# ---------------------------------------------------------------- SMS batch control

async def _sms_menu(session, transport, chat, user):
    from app.modules.sms import service as sms
    from app.modules.sms.models import SmsBatch
    if not await sms.can_review(session, user):
        await send(transport, chat, "دسترسی کنترل پیامک را ندارید.")
        return
    batches = (await session.execute(select(SmsBatch).where(
        SmsBatch.tenant_id == current_tenant_id(), SmsBatch.status.in_(("draft", "approved", "sending", "paused")))
        .order_by(SmsBatch.created_at.desc()).limit(5))).scalars().all()
    if not batches:
        await send(transport, chat, "دسته‌ای در صف نیست.")
        return
    for b in batches:
        c = await sms.batch_counts(session, b.id)
        btn = [[("🚀 ارسال همه", f"sms:send:{b.id}")]] if b.status in ("draft", "approved") else None
        await send(transport, chat, f"«{b.name}» — {b.status}\nکل {_fa(c['total'])} | ارسال‌شده {_fa(c.get('sent', 0))} | "
                                    f"ناموفق {_fa(c.get('failed', 0))}", btn)


async def _sms_action(session, transport, chat, user, action: str, batch_id):
    from app.modules.sms import service as sms
    from app.modules.sms.models import SmsBatch, SmsLine
    if not await sms.can_review(session, user):
        await send(transport, chat, "دسترسی ارسال پیامک را ندارید.")
        return
    b = await session.get(SmsBatch, batch_id)
    if b is None:
        return
    if action == "send":
        line = await session.get(SmsLine, b.line_id) if b.line_id else None
        if line is not None and line.driver == "android_gateway" and not (line.driver_config or {}).get("local_url"):
            session.add(BotState(tenant_id=current_tenant_id(), transport=transport, chat_id=chat,
                                 state="awaiting_gateway_ip", data={"batch_id": str(b.id), "line_id": str(line.id)}))
            await send(transport, chat, "آدرس IP گوشی (گیت‌وی سیم‌کارت) را بفرستید. مثال: 192.168.1.20")
            return
        await _start_batch(session, transport, chat, user, b)


async def _start_batch(session, transport, chat, user, batch):
    from app.modules.sms import service as sms
    await sms.send_batch(session, batch, user)
    await send(transport, chat, f"ارسال «{batch.name}» شروع شد (وضعیت: {batch.status}).")


async def _on_state(session, transport, chat, user, st: BotState, text: str):
    from app.modules.sms.models import SmsBatch, SmsLine
    if st.state == "awaiting_gateway_ip":
        try:
            ip = ipaddress.ip_address(text.strip())
        except ValueError:
            await send(transport, chat, "این IP معتبر نیست. دوباره بفرستید یا /cancel")
            return
        if not ip.is_private:
            await send(transport, chat, "فقط آدرس شبکه داخلی (مثل 192.168.x.x) پذیرفته می‌شود.")
            return
        line = await session.get(SmsLine, uuid.UUID(st.data["line_id"]))
        line.driver_config = {**(line.driver_config or {}), "local_url": f"http://{ip}:8080"}
        b = await session.get(SmsBatch, uuid.UUID(st.data["batch_id"]))
        await session.delete(st)
        await session.flush()
        await _start_batch(session, transport, chat, user, b)


async def post_batch_report(session, batch):
    """sms.service hook: the final report of a batch goes to the manager channel and the requester."""
    r = batch.report or {}
    text = f"📨 دسته «{batch.name}» تمام شد: ارسال‌شده {_fa(r.get('sent', 0))}، ناموفق {_fa(r.get('failed', 0))}"
    await broadcast(session, "sms_batches", text)
    if batch.requested_by:
        u = await session.get(User, batch.requested_by)
        if u is not None:
            await push_to_user(session, u, text)


# ---------------------------------------------------------------- hooks into other modules

async def _important_hook(user: User, n) -> list[str]:
    from app.core.db import sessionmaker  # noqa: F401
    text = f"🔔 {n.title}" + (f"\n{n.body}" if getattr(n, "body", None) else "")
    return await push_to_user(None, user, text)


async def _reminder(session, user, activity, text: str) -> bool:
    btn = [[("✔ انجام شد", f"act:done:{activity.id}"), ("⏰ ۱ساعت", f"act:1h:{activity.id}"),
            ("⏰ فردا", f"act:1d:{activity.id}")]]
    return bool(await push_to_user(session, user, text, buttons=btn))


def install_hooks():
    from app.modules.activities import service as act
    from app.modules.sms import service as sms
    from app.shared import notifications
    if _important_hook not in notifications.IMPORTANT_HOOKS:
        notifications.IMPORTANT_HOOKS.append(_important_hook)
    for t in TRANSPORTS:
        act.REMINDER_CHANNELS[t] = _reminder_for(t)
    if post_batch_report not in sms.BATCH_DONE_HOOKS:
        sms.BATCH_DONE_HOOKS.append(post_batch_report)


def _reminder_for(transport):
    async def fn(session, user, activity, text):
        chat = chat_of(user, transport)
        if not chat or not configured(transport):
            return None                      # not linked / not configured: stays "pending", not a failure
        return await send(transport, chat, text, [[("✔ انجام شد", f"act:done:{activity.id}"),
                                                    ("⏰ ۱ساعت", f"act:1h:{activity.id}"), ("⏰ فردا", f"act:1d:{activity.id}")]])
    return fn


# ---------------------------------------------------------------- group channel events

async def _express_number(session, day) -> int:
    row = (await session.execute(pg_insert(BotCounter).values(
        tenant_id=current_tenant_id(), key="express", day=day, n=1).on_conflict_do_update(
        index_elements=["tenant_id", "key", "day"], set_={"n": BotCounter.n + 1}).returning(BotCounter.n))).scalar_one()
    return row


async def _is_express(session, item) -> bool:
    from app.modules.automation.common import custom_value
    from app.modules.pipelines.models import Stage
    if (await custom_value(session, item, "shipping_type")) == "express":
        return True
    st = await session.get(Stage, item.stage_id)
    return bool(st and st.name == "اکسپرس")


def _order_text(item, person_name, prefix) -> str:
    amount = f"{int(item.amount or 0):,}"
    return f"{prefix} #{_fa(item.number) if getattr(item, 'number', None) else ''}\n{item.title}\nمشتری: {person_name or '—'}\nمبلغ: {_fa(amount)} تومان"


async def _announce(session, item, express_only=False):
    from app.modules.people.models import Person
    from app.modules.pipelines.models import Pipeline
    pl = await session.get(Pipeline, item.pipeline_id)
    if item.kind != "deal" or pl is None or pl.name != "سفارشات":
        return
    if item.external_ref and ":" in item.external_ref:
        return                                    # marketplace orders are announced by the sync module (order.synced)
    p = await session.get(Person, item.person_id) if item.person_id else None
    name = p.display_name if p else None
    express = await _is_express(session, item)
    if not express_only and not await _seen(session, f"order:{item.id}"):
        await broadcast(session, "new_orders", _order_text(item, name, "🆕 سفارش جدید"))
    if express and not await _seen(session, f"express:{item.id}"):
        n = await _express_number(session, jalali.tehran_today())
        await broadcast(session, "express_orders", _order_text(item, name, f"⚡ اکسپرس شماره {_fa(n)} امروز"))


@subscribe("deal.created")
async def _on_deal_created(session, evt):
    from app.modules.pipelines.models import PipelineItem
    item = await session.get(PipelineItem, evt.entity_id)
    if item is not None:
        await _announce(session, item)


@subscribe("item.stage_changed")
async def _on_stage(session, evt):
    from app.modules.pipelines.models import PipelineItem
    item = await session.get(PipelineItem, evt.entity_id)
    if item is not None:
        await _announce(session, item, express_only=True)


@subscribe("sync.outage")
async def _on_outage(session, evt):
    p = evt.payload or {}
    await broadcast(session, "sync_alerts", f"🚨 قطعی همگام‌سازی «{p.get('source', '؟')}» بیش از {_fa(p.get('minutes', 30))} دقیقه")


async def alert_sync_outage(session, source: str, minutes: int):
    from app.core.events import emit
    emit(session, "sync.outage", None, None, {"source": source, "minutes": minutes})


install_hooks()
