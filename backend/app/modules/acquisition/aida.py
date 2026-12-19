"""Website sales assistant (Didar «آیدا»): answers visitors from the company's own FAQ/knowledge, asks for a name and
mobile, and turns the conversation into a lead card. With the AI module switched on it answers with the LLM (grounded
in the knowledge text); without it, it still works from the FAQ by keyword overlap and hands over to a colleague."""
import re
import secrets
from datetime import timedelta

from sqlalchemy import func, select

from app.core.base import utcnow
from app.core.context import current_tenant_id
from app.core.events import emit
from app.modules.acquisition.models import ChatMessage, ChatSession
from app.modules.identity.service import Conflict
from app.modules.integrations import settings as modset
from app.shared.search import normalize_fa, normalize_phone

DEFAULTS = {"enabled": False, "name": "آیدا", "color": "#f59e0b", "greeting": "سلام! من آیدا هستم، دستیار فروش. چطور می‌توانم کمکتان کنم؟",
            "about": "", "faq": [], "ask_contact_after": 2, "contact_prompt": "برای اینکه همکارانم دقیق راهنمایی‌تان کنند، نام و شماره موبایلتان را بنویسید.",
            "fallback": "سؤال خوبی است؛ همکاران فروش ما دقیق‌تر جواب می‌دهند. شماره‌تان را بگذارید تا با شما تماس بگیرند.",
            "thanks": "ممنون! همکاران ما به‌زودی با شما تماس می‌گیرند.", "pipeline_id": "", "owner_id": "", "notify_user_ids": []}
modset.DEFAULTS.setdefault("aida", DEFAULTS)
MOBILE = re.compile(r"(?:\+?98|0)?9\d{9}")
WORD = re.compile(r"[\w\u0600-\u06FF]{2,}")
STOP = {"سلام", "برای", "این", "که", "از", "به", "با", "را", "چه", "چی", "چطور", "است", "هست", "دارید", "دارین", "می", "من", "شما", "یک", "و", "در"}


async def settings(session) -> dict:
    return await modset.get(session, "aida")


def _words(t: str) -> set[str]:
    return {w for w in WORD.findall(normalize_fa(t or "").lower()) if w not in STOP}


def faq_answer(faq: list[dict], text: str) -> str | None:
    """Best FAQ whose question shares the most words with the visitor's message (at least one meaningful word)."""
    words = _words(text)
    best, score = None, 0
    for f in faq or []:
        s = len(words & _words(f.get("q", "")))
        if s > score:
            best, score = f, s
    return best.get("a") if best and score >= 1 else None


async def start(session, page_url: str | None, ip: str | None) -> ChatSession:
    cfg = await settings(session)
    if not cfg.get("enabled"):
        raise Conflict("گفتگوی آنلاین خاموش است")
    if ip:
        n = (await session.execute(select(func.count()).select_from(ChatSession).where(
            ChatSession.ip == ip, ChatSession.created_at >= utcnow() - timedelta(hours=1)))).scalar_one()
        if n >= 20:
            raise Conflict("تعداد گفتگوها زیاد بود؛ کمی بعد دوباره تلاش کنید")
    s = ChatSession(token=secrets.token_urlsafe(24), page_url=(page_url or "")[:500] or None, ip=ip)
    session.add(s)
    await session.flush()
    session.add(ChatMessage(session_id=s.id, role="bot", text=cfg["greeting"]))
    await session.flush()
    return s


async def _history(session, s: ChatSession, limit: int = 12) -> list[ChatMessage]:
    rows = (await session.execute(select(ChatMessage).where(ChatMessage.session_id == s.id).order_by(ChatMessage.at.desc()).limit(limit))).scalars().all()
    return list(reversed(rows))


async def _ai_reply(session, cfg: dict, s: ChatSession, text: str) -> str | None:
    from app.modules.ai import service as ai
    from app.modules.ai.models import AiLog
    from app.modules.ai.providers import LLMError
    acfg = await ai.get_config(session)
    if not acfg.get("enabled"):
        return None
    faq = "\n".join(f"- پرسش: {f.get('q')} | پاسخ: {f.get('a')}" for f in cfg.get("faq") or [])
    system = (f"تو {cfg['name']} هستی، فروشنده‌ی آنلاین این کسب‌وکار. فقط فارسی، کوتاه (حداکثر سه جمله) و مؤدبانه بنویس. "
              "فقط از اطلاعات زیر استفاده کن و قیمت یا قولی نساز؛ اگر نمی‌دانی بگو همکاران فروش تماس می‌گیرند و شماره بخواه.\n"
              f"درباره‌ی کسب‌وکار:\n{cfg.get('about') or '-'}\nپرسش‌های پرتکرار:\n{faq or '-'}")
    convo = "\n".join(f"{'مشتری' if m.role == 'visitor' else 'تو'}: {m.text}" for m in await _history(session, s))
    try:
        res = await ai.provider_for(acfg).complete(system, f"{convo}\nمشتری: {text}\nتو:", task="aida", max_tokens=300)
    except LLMError:
        session.add(AiLog(user_id=None, feature="aida", provider=acfg["provider"], ok=False))
        return None
    session.add(AiLog(user_id=None, feature="aida", provider=acfg["provider"], tokens_in=res.tokens_in, tokens_out=res.tokens_out))
    return (res.text or "").strip() or None


async def capture_contact(session, s: ChatSession, name: str | None, mobile: str | None) -> bool:
    """First time a valid mobile appears: person + lead card with the transcript; returns True when a lead was made."""
    from app.modules.acquisition.service import upsert_person
    from app.modules.pipelines import service as pipe_svc
    cfg = await settings(session)
    m = normalize_phone(mobile or "")
    if not re.fullmatch(r"09\d{9}", m):
        return False
    s.mobile = m
    if name:
        s.name = name.strip()[:150]
    if s.status == "lead":
        return False
    owner = cfg.get("owner_id") or None
    person, _ = await upsert_person(session, name=s.name, mobile=m, owner_id=owner, source="chat")
    s.person_id = person.id
    if cfg.get("pipeline_id"):
        lines = [f"{'مشتری' if x.role == 'visitor' else cfg['name']}: {x.text}" for x in await _history(session, s, 40)]
        item, _ = await pipe_svc.create_item(session, kind="case", title=f"گفتگوی سایت — {person.display_name or m}", pipeline_id=cfg["pipeline_id"],
                                             owner_id=owner, user=None, person_id=person.id,
                                             description="گفتگو با دستیار فروش سایت" + (f" ({s.page_url})" if s.page_url else "") + "\n\n" + "\n".join(lines))
        s.item_id = item.id
    s.status = "lead"
    await session.flush()
    await modset.notify_users(session, [*(cfg.get("notify_user_ids") or []), owner], f"سرنخ جدید از گفتگوی سایت: {person.display_name or m}",
                              None, f"/cases/{s.item_id}" if s.item_id else f"/people/{person.id}", category="assigned_to_me", important=True)
    emit(session, "chat.lead", "chat", s.id, {"person_id": str(person.id), "item_id": str(s.item_id) if s.item_id else None})
    return True


async def message(session, s: ChatSession, text: str) -> dict:
    cfg = await settings(session)
    text = (text or "").strip()[:1000]
    if not text:
        raise Conflict("پیام خالی است")
    if s.messages >= 60:
        raise Conflict("این گفتگو طولانی شد؛ همکاران ما با شما تماس می‌گیرند")
    session.add(ChatMessage(session_id=s.id, role="visitor", text=text))
    s.messages += 1
    s.last_at = utcnow()
    norm = normalize_fa(text)
    found = MOBILE.search(norm.replace(" ", "").replace("-", ""))
    lead = False
    if found:
        name = re.sub(r"[\d+\s\-]{10,}", " ", norm).strip(" :،,-.\n") or None
        lead = await capture_contact(session, s, name if name and len(name) < 60 else None, found.group(0))
    if lead or (found and s.status == "lead"):
        reply = cfg["thanks"]
    else:
        reply = await _ai_reply(session, cfg, s, text) or faq_answer(cfg.get("faq") or [], text) or cfg["fallback"]
    ask = s.status != "lead" and s.messages >= int(cfg.get("ask_contact_after") or 2)
    if ask and cfg["contact_prompt"] not in reply and cfg["fallback"] != reply:
        reply = f"{reply}\n{cfg['contact_prompt']}"
    session.add(ChatMessage(session_id=s.id, role="bot", text=reply))
    await session.flush()
    return {"reply": reply, "ask_contact": ask and s.status != "lead", "lead": s.status == "lead"}
