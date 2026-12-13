"""Module 12.1 — form submission pipeline: spam checks, upsert person, create case/deal, UTM, owner, club, SMS."""
import logging
import re
import uuid
from datetime import timedelta

from sqlalchemy import func, select

from app.core.base import utcnow
from app.core.events import emit
from app.modules.forms.models import FIELD_TYPES, FormSubmission, WebForm
from app.modules.identity.service import Conflict
from app.modules.integrations import settings as modset
from app.modules.people import service as people_svc
from app.modules.pipelines import service as pipe_svc
from app.shared.search import normalize_phone

log = logging.getLogger(__name__)
UTM_KEYS = ("source", "medium", "campaign", "term", "content")
DEFAULT_CAPTCHA = {"honeypot": True, "min_seconds": 3, "rate_per_hour": 30}
MAPS_TO_BASIC = {"person.first_name", "person.last_name", "person.mobile", "person.email", "person.city", "person.birthday", "note", "none"}


class Spam(Exception):
    pass


def validate_definition(fields: list[dict]) -> list[dict]:
    """Normalises the builder's field list; raises Conflict on mistakes the owner can fix."""
    out, seen = [], set()
    for f in fields or []:
        key = re.sub(r"[^a-zA-Z0-9_]", "", str(f.get("key") or "")) or f"f{len(out) + 1}"
        if key in seen:
            raise Conflict(f"کلید تکراری در فیلدها: {key}")
        seen.add(key)
        t = f.get("type", "text")
        if t not in FIELD_TYPES:
            raise Conflict("نوع فیلد نامعتبر است")
        if not (f.get("label") or "").strip():
            raise Conflict("هر فیلد باید برچسب داشته باشد")
        maps = f.get("maps_to") or "note"
        if not (maps in MAPS_TO_BASIC or maps.startswith("custom.")):
            raise Conflict(f"مقصد فیلد «{f['label']}» نامعتبر است")
        if t in ("select", "multiselect") and not f.get("options"):
            raise Conflict(f"برای فیلد «{f['label']}» گزینه‌ها را وارد کنید")
        out.append({"key": key, "label": f["label"].strip(), "type": t, "maps_to": maps, "required": bool(f.get("required")),
                    "options": [str(o) for o in f.get("options") or []], "placeholder": f.get("placeholder")})
    if not out:
        raise Conflict("فرم باید دست‌کم یک فیلد داشته باشد")
    return out


def public_definition(form: WebForm) -> dict:
    cap = {**DEFAULT_CAPTCHA, **(form.captcha or {})}
    return {"id": str(form.id), "name": form.name, "fields": form.fields, "success_message": form.success_message,
            "redirect_url": form.redirect_url, "honeypot": bool(cap["honeypot"]), "min_seconds": cap["min_seconds"]}


def _clean_utm(utm: dict | None) -> dict:
    u = {}
    for k in UTM_KEYS:
        v = (utm or {}).get(k) or (utm or {}).get(f"utm_{k}")
        if v:
            u[k] = str(v)[:200]
    return u


async def _rate_limited(session, form: WebForm, ip: str | None) -> bool:
    cap = {**DEFAULT_CAPTCHA, **(form.captcha or {})}
    if not ip or not cap.get("rate_per_hour"):
        return False
    n = (await session.execute(select(func.count()).select_from(FormSubmission).where(
        FormSubmission.form_id == form.id, FormSubmission.ip == ip, FormSubmission.created_at > utcnow() - timedelta(hours=1)))).scalar_one()
    return n > int(cap["rate_per_hour"])          # the pending submission itself is already counted (autoflush)


def _answers(form: WebForm, payload: dict) -> tuple[dict, list[str]]:
    """Validates answers against the definition. Returns ({key: value}, errors)."""
    out, errors = {}, []
    for f in form.fields:
        v = payload.get(f["key"])
        if isinstance(v, str):
            v = v.strip()
        if f["type"] == "checkbox":
            v = bool(v) and str(v).lower() not in ("false", "0", "no")
        empty = v in (None, "", [], False) if f["type"] != "checkbox" else not v
        if empty:
            if f["required"]:
                errors.append(f"«{f['label']}» را وارد کنید")
            continue
        if f["type"] == "phone" or f["maps_to"] == "person.mobile":
            n = normalize_phone(str(v))
            if not re.fullmatch(r"09\d{9}", n or ""):
                errors.append(f"شماره موبایل «{f['label']}» درست نیست")
                continue
            v = n
        if f["type"] == "email" and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", str(v)):
            errors.append(f"ایمیل «{f['label']}» درست نیست")
            continue
        if f["type"] == "select" and str(v) not in f["options"]:
            errors.append(f"گزینه‌ی «{f['label']}» معتبر نیست")
            continue
        if f["type"] == "multiselect":
            v = [str(x) for x in (v if isinstance(v, list) else [v])]
            if any(x not in f["options"] for x in v):
                errors.append(f"گزینه‌ی «{f['label']}» معتبر نیست")
                continue
        if f["type"] == "number":
            try:
                v = float(v)
            except (TypeError, ValueError):
                errors.append(f"«{f['label']}» باید عدد باشد")
                continue
        out[f["key"]] = v
    return out, errors


async def submit(session, form: WebForm, payload: dict, *, ip: str | None = None, utm: dict | None = None, referrer: str | None = None,
                 client_id: str | None = None, elapsed_seconds: float | None = None, honeypot: str | None = None) -> FormSubmission:
    """Runs the whole pipeline. Raises Conflict for user errors; spam is recorded and acknowledged silently
    (the bot sees success but nothing is created)."""
    if not form.active:
        raise Conflict("این فرم غیرفعال است")
    if client_id:
        ex = (await session.execute(select(FormSubmission).where(FormSubmission.form_id == form.id, FormSubmission.client_id == client_id))).scalar_one_or_none()
        if ex is not None:
            return ex                                                  # offline queue retry: same answer, nothing created twice
    cap = {**DEFAULT_CAPTCHA, **(form.captcha or {})}
    sub = FormSubmission(form_id=form.id, client_id=client_id, payload=payload, ip=ip, utm=_clean_utm(utm), referrer=(referrer or "")[:500] or None)
    session.add(sub)
    reason = None
    if cap["honeypot"] and honeypot:
        reason = "honeypot"
    elif elapsed_seconds is not None and elapsed_seconds < float(cap.get("min_seconds", 3)):
        reason = "too_fast"
    if reason:
        sub.status, sub.reason = "spam", reason
        await session.flush()
        return sub
    if await _rate_limited(session, form, ip):
        sub.status, sub.reason = "spam", "rate_limit"
        await session.flush()
        raise Conflict("تعداد ثبت‌ها زیاد بود؛ کمی بعد دوباره تلاش کنید")
    answers, errors = _answers(form, payload)
    if errors:
        if sub in session.new:
            session.expunge(sub)
        else:
            await session.delete(sub)
        raise Conflict("؛ ".join(errors))
    person = await _upsert_person(session, form, answers)
    sub.person_id = person.id if person else None
    item = await _create_item(session, form, answers, person, sub)
    sub.item_id = item.id if item else None
    sub.status = "ok"
    await session.flush()
    emit(session, "form.submitted", "web_forms", form.id, {"submission_id": str(sub.id), "person_id": str(sub.person_id) if sub.person_id else None,
                                                            "item_id": str(sub.item_id) if sub.item_id else None, "form": form.name})
    await modset.notify_users(session, form.notify_user_ids or [], f"ثبت جدید در فرم «{form.name}»",
                              (person.display_name if person else "بدون نام"), f"/cases/{item.id}" if item and item.kind == "case" else None)
    return sub


async def _upsert_person(session, form: WebForm, answers: dict):
    first = last = mobile = email = city = birthday = None
    custom = {}
    for f in form.fields:
        v = answers.get(f["key"])
        if v is None:
            continue
        m = f["maps_to"]
        if m == "person.first_name":
            first = v
        elif m == "person.last_name":
            last = v
        elif m == "person.mobile":
            mobile = v
        elif m == "person.email":
            email = v
        elif m == "person.city":
            city = v
        elif m == "person.birthday":
            try:
                from datetime import date as _d
                birthday = _d.fromisoformat(str(v))
            except ValueError:
                pass
        elif m.startswith("custom."):
            custom[m.split(".", 1)[1]] = v
    if not (mobile or email or first or last):
        return None
    phones = [people_svc.PhoneIn(mobile, "mobile", True, False)] if mobile else []
    addrs = [people_svc.AddressIn(city=city, is_default=True)] if city else []
    extra = {"custom": custom} if custom else {}
    if birthday:
        extra["birthday"] = birthday
    p, created, _ = await people_svc.create_person(session, first_name=first, last_name=last, phones=phones, emails=[email] if email else [],
                                                   addresses=addrs, source="api", source_id=form.source_id, **extra)
    if not created and (first or last) and not (p.first_name or p.last_name):
        await people_svc.update_person(session, p, {"first_name": first, "last_name": last})
    if form.club_join and mobile:
        from app.modules.club import service as club
        await club.ensure_member(session, p, via="form")
    if form.confirmation_sms and mobile:
        from app.modules.sms import service as sms
        await sms.send_text(session, mobile, form.confirmation_sms.replace("{name}", p.display_name or ""), kind="auto", person_id=p.id)
    return p


async def _create_item(session, form: WebForm, answers: dict, person, sub):
    t = form.target or {}
    kind = t.get("kind")
    if kind not in ("case", "deal"):
        return None
    lines = []
    for f in form.fields:
        v = answers.get(f["key"])
        if v in (None, "", []):
            continue
        lines.append(f"{f['label']}: {'، '.join(v) if isinstance(v, list) else ('بله' if v is True else v)}")
    foot = []
    if sub.utm:
        foot.append("UTM: " + "، ".join(f"{k}={v}" for k, v in sub.utm.items()))
    if sub.referrer:
        foot.append(f"ارجاع‌دهنده: {sub.referrer}")
    title = f"{form.name} — {person.display_name}" if person and person.display_name else form.name
    owner = (form.owner_rule or {}).get("user_id") if (form.owner_rule or {}).get("mode") == "fixed" else None
    item, _ = await pipe_svc.create_item(session, kind=kind, title=title, pipeline_id=t.get("pipeline_id"), stage_id=t.get("stage_id"),
                                         owner_id=uuid.UUID(str(owner)) if owner else None, user=None, person_id=person.id if person else None,
                                         tags=form.tags or [], source_id=form.source_id, description="\n".join(lines + foot))
    return item


def dig(data, dotted: str):
    cur = data
    for part in dotted.split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        elif isinstance(cur, list) and part.isdigit() and int(part) < len(cur):
            cur = cur[int(part)]
        else:
            return None
    return cur


def map_webhook(form: WebForm, body: dict) -> dict:
    """Gravity Forms / Porsline / other tools: external keys (dotted paths) -> this form's field keys."""
    out = {}
    for ext, key in (form.webhook_mapping or {}).items():
        v = dig(body, ext)
        if v is not None:
            out[key] = v
    return out
