"""Module 12.6 — AI assistant. Read-only by construction: nothing here writes business data; the only row written is the AiLog.
Prompts are built from objects loaded through the same visibility rules as the web app."""
import hashlib
import json
import logging
import uuid

from sqlalchemy import select

from app.core.config import get_settings
from app.core.secrets import decrypt_json, encrypt_json
from app.core.visibility import can, visible
from app.modules.ai.models import AiLog
from app.modules.ai.providers import FakeProvider, LLMError, LLMProvider, OpenAICompatProvider, parse_json
from app.modules.identity.service import Conflict
from app.modules.integrations import settings as modset
from app.shared import filter_engine as fe

log = logging.getLogger(__name__)
SYSTEM = "تو دستیار فروش فرازهنر (صنایع دستی و هدیه سازمانی) هستی. فقط فارسی ساده و کوتاه بنویس. هیچ اطلاعاتی از خودت نساز؛ فقط از متن داده‌شده استفاده کن."
_fake = FakeProvider()
PROVIDER_FACTORIES: dict = {}          # tests/plugins register extra providers: name -> callable(settings) -> LLMProvider


def set_fake(p: FakeProvider | None):
    global _fake
    _fake = p or FakeProvider()


def fake() -> FakeProvider:
    return _fake


async def get_config(session) -> dict:
    return await modset.get(session, "ai")


def public_config(cfg: dict) -> dict:
    return {"enabled": cfg["enabled"], "provider": cfg["provider"], "base_url": cfg["base_url"], "model": cfg["model"], "has_key": bool(cfg.get("api_key_enc")),
            "disabled_user_ids": cfg["disabled_user_ids"], "cost_per_1k_in": cfg["cost_per_1k_in"], "cost_per_1k_out": cfg["cost_per_1k_out"]}


async def save_config(session, body: dict) -> dict:
    vals = {k: body[k] for k in ("enabled", "provider", "base_url", "model", "disabled_user_ids", "cost_per_1k_in", "cost_per_1k_out") if k in body}
    if "disabled_user_ids" in vals:
        vals["disabled_user_ids"] = [str(u) for u in vals["disabled_user_ids"]]
    if vals.get("provider", "fake") not in ("fake", "openai") and vals["provider"] not in PROVIDER_FACTORIES:
        raise Conflict("ارائه‌دهنده‌ی نامعتبر")
    if body.get("api_key"):
        vals["api_key_enc"] = encrypt_json({"key": body["api_key"]})
    if vals.get("provider") == "openai" or (await get_config(session))["provider"] == "openai":
        from app.modules.sms.service import safe_url
        url = vals.get("base_url", (await get_config(session))["base_url"])
        if url and not safe_url(url):
            raise Conflict("نشانی سرویس امن نیست (فقط آدرس عمومی با HTTPS)")
    return public_config(await modset.put(session, "ai", vals))


def provider_for(cfg: dict) -> LLMProvider:
    name = cfg["provider"]
    if name in PROVIDER_FACTORIES:
        return PROVIDER_FACTORIES[name](cfg)
    if name == "openai":
        return OpenAICompatProvider(cfg["base_url"], decrypt_json(cfg.get("api_key_enc")).get("key", ""), cfg["model"])
    return _fake


async def _run(session, user, feature: str, prompt: str, *, task: str, max_tokens: int = 600) -> str:
    """Gate (global switch, per-user switch, permission) -> provider -> log. Never raises for a provider failure without logging it."""
    if not can(user, "ai.use"):
        raise Conflict("دسترسی دستیار هوشمند برای شما فعال نیست")
    cfg = await get_config(session)
    if not cfg["enabled"]:
        raise Conflict("دستیار هوشمند خاموش است؛ مالک می‌تواند آن را در تنظیمات روشن کند")
    if str(user.id) in [str(u) for u in cfg["disabled_user_ids"]]:
        raise Conflict("دستیار هوشمند برای شما غیرفعال شده است")
    prov = provider_for(cfg)
    try:
        res = await prov.complete(SYSTEM, prompt, task=task, max_tokens=max_tokens)
    except LLMError:
        session.add(AiLog(user_id=user.id, feature=feature, provider=prov.name, ok=False))
        await session.commit()
        raise Conflict("پاسخی از سرویس هوش مصنوعی دریافت نشد؛ کمی بعد دوباره تلاش کنید")
    cost = res.tokens_in / 1000 * float(cfg["cost_per_1k_in"]) + res.tokens_out / 1000 * float(cfg["cost_per_1k_out"])
    session.add(AiLog(user_id=user.id, feature=feature, provider=prov.name, tokens_in=res.tokens_in, tokens_out=res.tokens_out, cost=cost))
    await session.flush()
    return res.text


# ------------------------------------------------------------------ context (visibility-aware)

async def _item_context(session, user, item_id) -> tuple[str, object]:
    from app.modules.activities.models import Activity, Note
    from app.modules.pipelines.models import PipelineItem, Stage
    from app.shared import jalali
    raw = (await session.execute(select(PipelineItem.kind).where(PipelineItem.id == item_id, PipelineItem.deleted_at.is_(None)))).scalar_one_or_none()
    item = None
    if raw is not None:
        item = (await session.execute(visible(select(PipelineItem).where(PipelineItem.id == item_id), user, raw, PipelineItem))).scalar_one_or_none()
    if item is None:
        raise Conflict("مورد پیدا نشد")
    st = await session.get(Stage, item.stage_id)
    show_amount = item.owner_id == user.id or can(user, "deals.see_others_amount")
    lines = [f"عنوان: {item.title}", f"نوع: {'معامله' if item.kind == 'deal' else 'کارت'}", f"مرحله: {st.name if st else '؟'}", f"وضعیت: {item.status}",
             f"ایجاد: {jalali.format_jalali_date(item.created_at.date())}"]
    if show_amount and item.kind == "deal":
        lines.append(f"مبلغ: {item.amount}")
    if item.description:
        lines.append(f"توضیح: {item.description[:500]}")
    notes = (await session.execute(select(Note).where(Note.item_id == item.id, Note.deleted_at.is_(None)).order_by(Note.created_at.desc()).limit(15))).scalars().all()
    acts = (await session.execute(select(Activity).where(Activity.item_id == item.id, Activity.deleted_at.is_(None)).order_by(Activity.due_at.desc()).limit(15))).scalars().all()
    lines += [f"- یادداشت: {n.body[:300]}" for n in reversed(notes)]
    lines += [f"- فعالیت ({'انجام شد' if a.done else 'برنامه‌ریزی'}): {a.title}" + (f" — {a.result[:200]}" if a.result else "") for a in reversed(acts)]
    return "\n".join(lines), item


async def _person_context(session, user, person_id) -> tuple[str, object]:
    from app.modules.activities.models import Note
    from app.modules.people.models import Person
    from app.modules.pipelines.models import PipelineItem
    p = (await session.execute(visible(select(Person).where(Person.id == person_id, Person.deleted_at.is_(None)), user, "person", Person))).scalar_one_or_none()
    if p is None:
        raise Conflict("شخص پیدا نشد")
    lines = [f"نام: {p.display_name}"]
    deals = (await session.execute(visible(select(PipelineItem).where(PipelineItem.person_id == p.id, PipelineItem.deleted_at.is_(None)).order_by(PipelineItem.created_at.desc()).limit(10), user, "deal", PipelineItem))).scalars().all()
    lines += [f"- معامله: {d.title} ({d.status})" for d in deals if d.kind == "deal"]
    notes = (await session.execute(select(Note).where(Note.person_id == p.id, Note.deleted_at.is_(None)).order_by(Note.created_at.desc()).limit(10))).scalars().all()
    lines += [f"- یادداشت: {n.body[:300]}" for n in reversed(notes) if n.item_id is None or any(d.id == n.item_id for d in deals)]
    return "\n".join(lines), p


async def _context(session, user, item_id=None, person_id=None):
    if item_id:
        return await _item_context(session, user, item_id)
    if person_id:
        return await _person_context(session, user, person_id)
    raise Conflict("یک معامله، کارت یا شخص مشخص کنید")


# ------------------------------------------------------------------ features

async def summarize(session, user, *, item_id=None, person_id=None) -> dict:
    ctx, _ = await _context(session, user, item_id, person_id)
    text = await _run(session, user, "summary", f"سابقه‌ی زیر را در دقیقاً ۵ نکته‌ی کوتاه فارسی خلاصه کن:\n{ctx}", task="summary")
    bullets = [b.strip("•-* ").strip() for b in text.splitlines() if b.strip()][:5]
    return {"bullets": bullets}


async def next_action(session, user, *, item_id=None, person_id=None) -> dict:
    ctx, _ = await _context(session, user, item_id, person_id)
    text = await _run(session, user, "next_action", f'بر پایه‌ی این سابقه بهترین قدم بعدی را پیشنهاد بده. فقط JSON با کلیدهای "action" و "reason" برگردان:\n{ctx}', task="next_action")
    try:
        d = parse_json(text)
        return {"action": str(d["action"])[:300], "reason": str(d.get("reason", ""))[:500]}
    except (LLMError, KeyError, TypeError):
        raise Conflict("پیشنهاد قابل خواندن نبود؛ دوباره تلاش کنید")


async def draft(session, user, *, kind: str, item_id=None, person_id=None, instruction: str = "") -> dict:
    if kind not in ("sms", "proforma_note"):
        raise Conflict("نوع متن نامعتبر است")
    ctx, _ = await _context(session, user, item_id, person_id)
    what = "یک پیامک کوتاه (حداکثر ۳ جمله)" if kind == "sms" else "یادداشت پیش‌فاکتور"
    text = await _run(session, user, "draft", f"{what} با لحن گرم و محترمانه‌ی فرازهنر بنویس. {instruction[:300]}\nسابقه:\n{ctx}", task="draft")
    return {"text": text.strip(), "note": "این متن فقط پیش‌نویس است و ارسال نشده."}


ASK_PARAMS = {"period", "start", "end", "granularity", "unit", "pipeline_ids", "user_ids", "source_ids", "channels"}


async def ask(session, user, question: str) -> dict:
    """Natural language -> {report, params, optional deal filter}. Validated, then executed with the asker's permissions."""
    from app.modules.analytics import reports
    from app.modules.analytics.metrics import Filters
    if not can(user, "reports.view"):
        raise Conflict("برای پرسش از گزارش‌ها دسترسی «دیدن گزارش‌ها» لازم است")
    catalog = "\n".join(f"- {k}: {v[1]}" for k, v in reports.REPORTS.items())
    text = await _run(session, user, "ask", (
        'پرسش را به JSON تبدیل کن: {"report": <کلید گزارش>, "params": {period: this_month|last_month|this_season|this_year|custom, start, end, unit: count|amount}, '
        '"filter": <فیلتر معاملات یا null>}. فقط JSON.\nگزارش‌ها:\n' + catalog + f"\nپرسش: {question[:500]}"), task="ask", max_tokens=400)
    try:
        plan = parse_json(text)
        name = plan["report"]
    except (LLMError, KeyError, TypeError):
        raise Conflict("پرسش به گزارش تبدیل نشد؛ ساده‌تر بنویسید")
    if name not in reports.REPORTS:
        raise Conflict("گزارش مناسبی برای این پرسش پیدا نشد")
    params = {k: v for k, v in (plan.get("params") or {}).items() if k in ASK_PARAMS}
    flt = plan.get("filter")
    try:
        f = Filters.from_params(params)
        desc = None
        if flt:
            fe.compile_filter(flt, "deal")                    # validates field keys and operators
            desc = fe.describe(flt, "deal")
    except (ValueError, KeyError, fe.FilterError) as e:
        raise Conflict(f"فیلتر ساخته‌شده معتبر نیست: {e}")
    result = await reports.run_report(session, name, f, user)
    extra = None
    if flt:
        from sqlalchemy import func
        from app.modules.pipelines.models import PipelineItem
        stmt = fe.apply_filter(select(func.count(), func.coalesce(func.sum(PipelineItem.amount), 0)).select_from(PipelineItem), flt, "deal", user)
        cnt, amt = (await session.execute(stmt)).one()
        extra = {"count": int(cnt), "amount": int(amt) if (can(user, "deals.see_others_amount") or user.role.is_owner) else None}
    return {"question": question, "plan": {"report": name, "params": params, "filter": flt}, "filter_description": desc,
            "result": {k: v for k, v in result.items() if k != "_cells"}, "filter_result": extra,
            "note": "این پاسخ از فیلتر بالا ساخته شده؛ قبل از تصمیم‌گیری آن را بررسی کنید."}


async def clean_names(session, user, names: list[str]) -> list[dict]:
    """Finglish -> Persian with a confidence score. The rule-based converter answers known names confidently; the provider (if on) fixes the rest."""
    from app.modules.people import finglish
    names = [n for n in names if (n or "").strip()][:50]
    out = []
    unknown = []
    for n in names:
        if not finglish.is_finglish(n):
            out.append({"original": n, "persian": n, "confidence": 1.0, "source": "unchanged"})
            continue
        words = n.split()
        known = sum(1 for w in words if w.lower() in finglish.NAMES)
        conf = round(known / len(words), 2) if words else 0.0
        out.append({"original": n, "persian": finglish.to_persian(n), "confidence": max(conf, 0.3) if conf < 1 else 1.0, "source": "rules"})
        if conf < 1:
            unknown.append(n)
    if unknown:
        cfg = await get_config(session)
        if cfg["enabled"] and can(user, "ai.use") and str(user.id) not in [str(u) for u in cfg["disabled_user_ids"]]:
            try:
                text = await _run(session, user, "names", 'نام‌های فینگلیش را به املای فارسی درست تبدیل کن. فقط JSON: [{"original":..,"persian":..,"confidence":0..1}]\n' + json.dumps(unknown, ensure_ascii=False), task="names")
                fixes = {d["original"]: d for d in parse_json(text) if isinstance(d, dict) and "original" in d and "persian" in d}
                for r in out:
                    d = fixes.get(r["original"])
                    if d:
                        r.update(persian=str(d["persian"]), confidence=round(min(max(float(d.get("confidence", 0.6)), 0.0), 0.95), 2), source="ai")
            except (LLMError, Conflict, ValueError, TypeError):
                pass
    return out
