"""Module 10 sync loop (SPEC 10.3): poll -> canonical -> exactly-once deal, alerting, mapping queue, express counter."""
import logging
import re
import ssl
from datetime import datetime, timedelta

import httpx
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.base import utcnow
from app.core.context import Actor, current_tenant_id, set_actor
from app.core.events import emit
from app.core.secrets import decrypt_json, encrypt_json
from app.modules.billing.models import Product
from app.modules.billing.service import STOCK_SOURCES, adjust_stock
from app.modules.sms.service import merge_config, mask_config
from app.modules.sync import adapters
from app.modules.sync.canonical import CanonicalOrder, Line
from app.modules.sync.models import SHORT, SOURCE_KEYS, Shipment, SyncOrder, SyncProductMap, SyncSource
from app.shared import jalali

log = logging.getLogger(__name__)
ALERT_AFTER = timedelta(minutes=30)
ALERT_REPEAT = timedelta(hours=2)
SECRET_KEYS = ("token", "password", "api_key", "secret", "consumer_secret", "consumer_key")


class UnmappedProduct(Exception):
    def __init__(self, key: str, title: str):
        super().__init__(f"محصول «{title}» ({key}) به محصول CRM نگاشت نشده است")
        self.key, self.title = key, title


# ---------------------------------------------------------------- sources

def get_config(src: SyncSource) -> dict:
    return decrypt_json(src.config_enc)


def set_config(src: SyncSource, cfg: dict):
    src.config_enc = encrypt_json(merge_config(get_config(src), cfg))


def mask(cfg: dict) -> dict:
    out = dict(cfg or {})
    for k in SECRET_KEYS:
        if out.get(k):
            out[k] = "••••" + str(out[k])[-3:]
    return out


async def ensure_sources(session: AsyncSession) -> list[SyncSource]:
    have = {s.key: s for s in (await session.execute(select(SyncSource))).scalars()}
    for key, name in SOURCE_KEYS.items():
        if key not in have:
            s = SyncSource(key=key, name=name, active=False, timezone_mode="naive_tehran" if key.startswith("snappshop") else "utc",
                           poll_interval_sec=300, ship_from_city="اصفهان")
            session.add(s)
            have[key] = s
    await session.flush()
    return list(have.values())


def adapter_for(src: SyncSource):
    cls = adapters.ADAPTERS[src.key]
    return cls(get_config(src))


def plain_cause(src: SyncSource, e: Exception) -> str:
    """Never leaks secrets: a short Persian reason only (SPEC 10.3)."""
    name = SOURCE_KEYS.get(src.key, src.key)
    msg = str(e)
    base = (get_config(src).get("base_url") or "")
    host = re.sub(r"^https?://", "", base).split("/")[0] or name
    cause = e
    while cause.__cause__ or cause.__context__:
        cause = cause.__cause__ or cause.__context__
    if isinstance(cause, ssl.SSLError) or "UNEXPECTED_EOF" in msg or "SSL" in msg:
        return f"اتصال امن به {host} قطع شد (SSL)"
    if isinstance(cause, httpx.ConnectError) or "Name or service not known" in msg or "getaddrinfo" in msg or "DNS" in msg:
        return f"سایت {host} در دسترس نیست"
    if isinstance(cause, (httpx.TimeoutException, TimeoutError)):
        return f"پاسخ {host} دیر رسید (timeout)"
    m = re.search(r"HTTP (\d{3})", msg)
    if m:
        return f"{name} خطای {m.group(1)} برگرداند"
    text = msg
    for v in get_config(src).values():
        if isinstance(v, str) and len(v) > 3:
            text = text.replace(v, "***")
    return f"خطا در {name}: {text[:120]}"


# ---------------------------------------------------------------- product mapping

async def resolve_product(session, src: SyncSource, ln: Line) -> Product:
    key = ln.external_product_id or ln.sku or ln.title
    for k in {x for x in (ln.external_product_id, ln.sku, ln.title) if x}:
        m = (await session.execute(select(SyncProductMap).where(SyncProductMap.source_id == src.id, SyncProductMap.external_key == k))).scalar_one_or_none()
        if m:
            return await session.get(Product, m.product_id)
    if ln.sku:
        p = (await session.execute(select(Product).where(Product.sku == ln.sku).limit(1))).scalar_one_or_none()
        if p:
            return p
    for code in {x for x in (ln.external_product_id, ln.sku) if x}:
        p = (await session.execute(select(Product).where(Product.marketplace_codes[src.key].astext == str(code)).limit(1))).scalar_one_or_none()
        if p:
            return p
    raise UnmappedProduct(key, ln.title)


async def map_lines(session, src, co: CanonicalOrder) -> list[dict]:
    out = []
    for ln in co.lines:
        p = await resolve_product(session, src, ln)
        out.append({"product_id": p.id, "title": p.title, "qty": ln.qty, "unit_price": ln.unit_price,
                    "discount_type": "amount", "discount_value": ln.discount})
    return out


async def map_product(session, src: SyncSource, external_key: str, product_id, title: str | None = None) -> int:
    """Manual mapping ('remember'); retries every failed order of that source. Returns how many got synced."""
    ex = (await session.execute(select(SyncProductMap).where(SyncProductMap.source_id == src.id, SyncProductMap.external_key == external_key))).scalar_one_or_none()
    if ex:
        ex.product_id, ex.external_title = product_id, title or ex.external_title
    else:
        session.add(SyncProductMap(source_id=src.id, external_key=external_key, external_title=title, product_id=product_id))
    await session.flush()
    n = 0
    for so in (await session.execute(select(SyncOrder).where(SyncOrder.source_id == src.id, SyncOrder.status == "failed"))).scalars():
        if await retry_order(session, so):
            n += 1
    return n


async def unmapped_queue(session) -> list[dict]:
    rows = (await session.execute(select(SyncOrder, SyncSource).join(SyncSource, SyncSource.id == SyncOrder.source_id)
                                  .where(SyncOrder.status == "failed", SyncOrder.error.like("محصول «%")))).all()
    seen: dict[tuple, dict] = {}
    for so, src in rows:
        co = canonical_from_json(so.canonical)
        for ln in co.lines:
            try:
                await resolve_product(session, src, ln)
            except UnmappedProduct as e:
                k = (str(src.id), e.key)
                d = seen.setdefault(k, {"source_id": str(src.id), "source": src.name, "external_key": e.key, "title": e.title, "orders": 0})
                d["orders"] += 1
    return list(seen.values())


# ---------------------------------------------------------------- orders

def canonical_from_json(d: dict) -> CanonicalOrder:
    d = dict(d)
    d["created_at_utc"] = datetime.fromisoformat(d["created_at_utc"])
    d["lines"] = [Line(**ln) for ln in d.get("lines", [])]
    return CanonicalOrder(**d)


def _strip_secrets(raw: dict) -> dict:
    return {k: ("***" if any(s in k.lower() for s in ("token", "password", "secret", "authorization")) else v) for k, v in raw.items()}


async def _custom_def(session, key):
    from app.shared.models import CustomFieldDef
    return (await session.execute(select(CustomFieldDef).where(CustomFieldDef.entity == "deal", CustomFieldDef.key == key, CustomFieldDef.deleted_at.is_(None)))).scalar_one_or_none()


async def next_express_seq(session, day=None) -> int:
    from app.modules.bots.service import _express_number
    return await _express_number(session, day or jalali.tehran_today())


def deal_title(src: SyncSource, co: CanonicalOrder, person_name: str | None) -> str:
    return f"{SHORT.get(src.key, src.key)} {co.external_id} — {person_name or co.customer_name_raw or 'بدون نام'}"[:250]


async def _owner_for(session, src):
    rule = src.default_owner_rule or {}
    if rule.get("user_id"):
        import uuid
        return uuid.UUID(str(rule["user_id"]))
    return None


async def create_deal_for(session, src: SyncSource, co: CanonicalOrder, ref: str):
    from app.modules.billing import service as bsv
    from app.modules.people import service as ps
    from app.modules.pipelines import service as pv
    if src.pipeline_id is None:
        raise RuntimeError("قیف یا مرحلهٔ منبع تنظیم نشده است")
    lines = await map_lines(session, src, co)          # raises UnmappedProduct before anything is created
    person = None
    if co.mobile:
        parts = (co.customer_name_raw or "").split(None, 1)
        person, _, _ = await ps.create_person(session, first_name=parts[0] if parts else None, last_name=parts[1] if len(parts) > 1 else None,
                                               phones=[ps.PhoneIn(co.mobile, "mobile", True, False)], emails=[co.email] if co.email else [], source="sync")
    else:
        person = await ps.get_system_person(session, "digikala_fbd")
    pname = person.display_name if person else None
    desc = (co.notes + "\n" if co.notes else "") + f"شناسه یکتای هماهنگ‌سازی: {ref}"
    item, created = await pv.create_item(session, kind="deal", title=deal_title(src, co, pname), pipeline_id=src.pipeline_id,
                                         stage_id=src.stage_id, owner_id=await _owner_for(session, src), user=None, external_ref=ref,
                                         person_id=person.id, lines=lines, amount=co.total or None, description=desc)
    if not created:
        return item, person
    if co.express:
        d = await _custom_def(session, "shipping_type")
        if d is not None:
            item.custom = {**(item.custom or {}), str(d.id): "express"}
    seq = await next_express_seq(session) if co.express else None
    session.add(Shipment(item_id=item.id, express=co.express, daily_seq=seq, seq_day=utcnow() if seq else None,
                         ship_from_city=src.ship_from_city))
    if co.paid and co.total > 0:
        await bsv.create_payment(session, item_id=item.id, amount=co.total, method="marketplace", paid_now=True,
                                 note=f"پرداخت {src.name}", reference=ref)
    await session.flush()
    return item, person


async def process_order(session, src: SyncSource, so: SyncOrder, co: CanonicalOrder) -> bool:
    """Returns True when the order is now synced. Failures are recorded on the sync order, never raised."""
    tok = set_actor(Actor(type="sync", name="همگام‌سازی سفارش"))
    try:
        try:
            async with session.begin_nested():
                item, person = await create_deal_for(session, src, co, so.external_ref)
                so.status, so.item_id, so.person_id, so.error = "synced", item.id, person.id if person else None, None
                so.synced_at = utcnow()
                emit(session, "order.synced", "pipeline_items", item.id,
                     {"source": src.key, "external_id": co.external_id, "express": co.express, "coupon_codes": co.coupon_codes,
                      "referral_code": co.referral_code, "total": co.total})
            return True
        except UnmappedProduct as e:
            so.status, so.error = "failed", str(e)
        except Exception as e:                          # noqa: BLE001
            log.exception("sync order %s failed", so.external_ref)
            so.attempts += 1
            so.status, so.error = "failed", str(e)[:500]
        return False
    finally:
        tok.var.reset(tok)


async def upsert_sync_order(session, src: SyncSource, co: CanonicalOrder, raw: dict) -> SyncOrder:
    ref = f"{src.key}:{co.external_id}"
    so = (await session.execute(select(SyncOrder).where(SyncOrder.external_ref == ref))).scalar_one_or_none()
    if so is None:
        so = SyncOrder(source_id=src.id, external_id=co.external_id, external_ref=ref, status="new", raw=_strip_secrets(raw),
                       canonical=co.to_json())
        session.add(so)
        await session.flush()
    return so


async def retry_order(session, so: SyncOrder) -> bool:
    if so.status != "failed":
        return False
    src = await session.get(SyncSource, so.source_id)
    return await process_order(session, src, so, canonical_from_json(so.canonical))


async def set_order_state(session, so: SyncOrder, status: str):
    if status not in ("manual", "ignored"):
        raise ValueError(status)
    so.status = status                  # never retried again
    await session.flush()


# ---------------------------------------------------------------- polling and alerts

async def poll(session, src: SyncSource, adapter=None, now: datetime | None = None) -> dict:
    now = now or utcnow()
    adapter = adapter or adapter_for(src)
    src.last_poll_at = now
    try:
        raws, cursor = await adapter.fetch_since(src.last_cursor)
    except Exception as e:                              # noqa: BLE001
        await record_failure(session, src, plain_cause(src, e), now)
        return {"fetched": 0, "error": True}
    synced = failed = 0
    for raw in raws:
        try:
            co = adapter.to_canonical(raw)
        except Exception as e:                          # noqa: BLE001
            ext = str(raw.get("id") or raw.get("order_id") or "?")
            ref = f"{src.key}:{ext}"
            so = (await session.execute(select(SyncOrder).where(SyncOrder.external_ref == ref))).scalar_one_or_none()
            if so is None:
                session.add(SyncOrder(source_id=src.id, external_id=ext, external_ref=ref, raw=_strip_secrets(raw), status="failed",
                                      error=f"قالب سفارش قابل خواندن نیست: {str(e)[:200]}", attempts=1))
            failed += 1
            continue
        so = await upsert_sync_order(session, src, co, raw)
        if so.status in ("synced", "manual", "ignored"):
            continue
        if await process_order(session, src, so, co):
            synced += 1
        else:
            failed += 1
    src.last_cursor = cursor
    await record_success(session, src, now)
    await session.flush()
    return {"fetched": len(raws), "synced": synced, "failed": failed}


async def record_failure(session, src: SyncSource, cause: str, now: datetime):
    src.consecutive_failures += 1
    src.last_error = cause
    src.failing_since = src.failing_since or now
    await session.flush()


async def record_success(session, src: SyncSource, now: datetime):
    was = src.failing_since is not None and (src.alert_state or {}).get("alerted")
    src.consecutive_failures, src.last_error, src.failing_since, src.last_success_at = 0, None, None, now
    if was:
        await _alert(session, f"✅ {src.name} دوباره در دسترس است و همگام‌سازی ادامه دارد")
        src.alert_state = {"alerted": False}
    await session.flush()


async def _alert(session, text: str):
    from app.modules.bots import service as bots
    await bots.broadcast(session, "sync_alerts", text)


async def check_alerts(session, now: datetime | None = None) -> int:
    """30+ minutes of continuous failure -> alert; repeated every 2 hours while it stays down."""
    now = now or utcnow()
    n = 0
    for src in (await session.execute(select(SyncSource).where(SyncSource.active.is_(True), SyncSource.failing_since.is_not(None)))).scalars():
        st = dict(src.alert_state or {})
        mins = int((now - src.failing_since).total_seconds() // 60)
        last = datetime.fromisoformat(st["last_alert_at"]) if st.get("last_alert_at") else None
        if now - src.failing_since >= ALERT_AFTER and (last is None or now - last >= ALERT_REPEAT):
            await _alert(session, f"🚨 {src.name}: {src.last_error or 'خطا'} — بیش از {jalali.fa_digits(str(mins))} دقیقه")
            src.alert_state = {"alerted": True, "last_alert_at": now.isoformat()}
            n += 1
    await session.flush()
    return n


async def run_due(session, now: datetime | None = None) -> int:
    now = now or utcnow()
    n = 0
    for src in (await session.execute(select(SyncSource).where(SyncSource.active.is_(True)))).scalars():
        if src.last_poll_at and (now - src.last_poll_at).total_seconds() < src.poll_interval_sec:
            continue
        await poll(session, src, now=now)
        n += 1
    await check_alerts(session, now)
    return n


# ---------------------------------------------------------------- dashboard

async def dashboard(session) -> list[dict]:
    today = utcnow().date()
    out = []
    for s in await ensure_sources(session):
        cnt = dict((await session.execute(select(SyncOrder.status, func.count()).where(SyncOrder.source_id == s.id).group_by(SyncOrder.status))).all())
        today_n = (await session.execute(select(func.count()).select_from(SyncOrder).where(
            SyncOrder.source_id == s.id, func.date(SyncOrder.first_seen_at) == today))).scalar_one()
        out.append({"id": str(s.id), "key": s.key, "name": s.name, "active": s.active, "light": "red" if s.failing_since else ("green" if s.active else "gray"),
                    "last_success_at": s.last_success_at, "last_error": s.last_error, "orders_today": today_n,
                    "failed": cnt.get("failed", 0), "consecutive_failures": s.consecutive_failures, "failing_since": s.failing_since,
                    "poll_interval_sec": s.poll_interval_sec})
    return out


# ---------------------------------------------------------------- order messages (Telegram/Bale)

def order_message(src: SyncSource, co_json: dict, item, shipment: Shipment | None) -> tuple[str, str]:
    """-> (topic, text). Express messages are the internal 4-line format."""
    short = SHORT.get(src.key, src.key)
    marker = "🔴" if src.key.startswith("digikala") else "🟢" if src.key.startswith("snappshop") else "🔵"
    first = (co_json.get("lines") or [{}])[0].get("title", "")
    if shipment and shipment.express:
        return "express_orders", "\n".join([f"⚡{marker} {shipment.daily_seq}-{short}", f"سفارش {co_json.get('external_id')}", first,
                                            shipment.ship_from_city or src.ship_from_city or ""])
    if src.key == "digikala_fbd":
        return "new_orders", f"📦 سفارش انبار دیجی‌کالا {co_json.get('external_id')}\n{first}"
    return "new_orders", f"{marker} سفارش جدید {short} #{co_json.get('external_id')}\n{first}\nمبلغ: {int(co_json.get('total') or 0):,}"


# ---------------------------------------------------------------- subscribers

from app.core.events import subscribe  # noqa: E402


@subscribe("order.synced")
async def _announce_order(session, evt):
    from app.modules.bots import service as bots
    from app.modules.pipelines.models import PipelineItem
    item = await session.get(PipelineItem, evt.entity_id)
    if item is None or not item.external_ref:
        return
    so = (await session.execute(select(SyncOrder).where(SyncOrder.external_ref == item.external_ref))).scalar_one_or_none()
    if so is None:
        return
    src = await session.get(SyncSource, so.source_id)
    sh = (await session.execute(select(Shipment).where(Shipment.item_id == item.id))).scalar_one_or_none()
    topic, text = order_message(src, so.canonical or {}, item, sh)
    await bots.broadcast(session, topic, text)


# ---------------------------------------------------------------- stock sync (SPEC 6.3.5, every 15 minutes)

async def woo_stock_sync(session, _=None) -> dict:
    """Pulls managed-stock quantities from the WooCommerce source (when active and configured) and writes
    them into stock_levels, matched by product code (sku) or marketplace_codes.woo (WooCommerce product id)."""
    src = (await session.execute(select(SyncSource).where(SyncSource.key == "woo"))).scalar_one_or_none()
    if src is None or not src.active or not get_config(src).get("base_url"):
        return {"woo": {"skipped": "inactive"}}
    adapter = adapter_for(src)
    warehouse = src.warehouse or "tehran"
    updated, unmapped, page = 0, 0, 1
    while True:
        data = await adapter._get("/wp-json/wc/v3/products", {"per_page": 100, "page": page})
        if not data:
            break
        for row in data:
            if not row.get("manage_stock"):
                continue
            qty = int(row.get("stock_quantity") or 0)
            sku, wid = row.get("sku"), str(row.get("id"))
            p = None
            if sku:
                p = (await session.execute(select(Product).where(Product.code == sku))).scalar_one_or_none()
            if p is None:
                p = (await session.execute(select(Product).where(Product.marketplace_codes["woo"].astext == wid))).scalar_one_or_none()
            if p is None:
                unmapped += 1
                continue
            await adjust_stock(session, p.id, warehouse, new_on_hand=qty, reason="sync", ref=f"woo:{wid}", source="woo")
            updated += 1
        if len(data) < 100:
            break
        page += 1
    src.last_poll_at = utcnow()
    await session.commit()
    return {"woo": {"updated": updated, "unmapped": unmapped}}


STOCK_SOURCES.append(woo_stock_sync)
