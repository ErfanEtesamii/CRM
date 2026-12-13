"""Module 12.2 — surveys: tokenized links, scoring, reward points, low-score follow-up, NPS/CSAT reports."""
import logging
import secrets
import uuid
from datetime import date, timedelta
from statistics import median

from sqlalchemy import func, select

from app.core.base import utcnow
from app.core.config import get_settings
from app.core.events import emit
from app.modules.identity.models import User
from app.modules.identity.service import Conflict
from app.modules.integrations import settings as modset
from app.modules.surveys.models import QUESTION_TYPES, Survey, SurveyLink, SurveyResponse

log = logging.getLogger(__name__)
FOLLOWUP_PIPELINE = "پیگیری نارضایتی"


def validate_questions(questions: list[dict]) -> list[dict]:
    out, seen = [], set()
    for q in questions or []:
        qid = str(q.get("id") or f"q{len(out) + 1}")
        if qid in seen:
            raise Conflict("شناسه‌ی پرسش تکراری است")
        seen.add(qid)
        t = q.get("type")
        if t not in QUESTION_TYPES:
            raise Conflict("نوع پرسش نامعتبر است")
        if not (q.get("label") or "").strip():
            raise Conflict("هر پرسش باید متن داشته باشد")
        if t in ("single", "multi") and len(q.get("options") or []) < 2:
            raise Conflict(f"برای پرسش «{q['label']}» دست‌کم دو گزینه لازم است")
        out.append({"id": qid, "type": t, "label": q["label"].strip(), "required": bool(q.get("required")),
                    "options": [str(o) for o in q.get("options") or []], "staff_user_ids": [str(u) for u in q.get("staff_user_ids") or []]})
    if not out:
        raise Conflict("نظرسنجی باید دست‌کم یک پرسش داشته باشد")
    return out


async def create_link(session, survey: Survey, *, person_id=None, item_id=None, ticket_item_id=None, staff_user_id=None, ttl_days: int = 30) -> SurveyLink:
    link = SurveyLink(survey_id=survey.id, token=secrets.token_urlsafe(9), person_id=person_id, item_id=item_id, ticket_item_id=ticket_item_id,
                      staff_user_id=staff_user_id, expires_at=utcnow() + timedelta(days=ttl_days))
    session.add(link)
    await session.flush()
    return link


def link_url(link: SurveyLink) -> str:
    return f"{get_settings().public_base_url.rstrip('/')}/s/{link.token}"


async def send(session, survey: Survey, *, person_id, item_id=None, ticket_item_id=None, staff_user_id=None, user=None) -> SurveyLink:
    """Creates the link and texts it. The link is returned even when no SMS line exists (staff can copy it)."""
    if not survey.active:
        raise Conflict("این نظرسنجی غیرفعال است")
    link = await create_link(session, survey, person_id=person_id, item_id=item_id, ticket_item_id=ticket_item_id, staff_user_id=staff_user_id)
    from app.modules.sms import service as sms
    mobile = await sms.primary_mobile(session, person_id) if person_id else None
    if mobile:
        m = await sms.send_text(session, mobile, survey.sms_text.replace("{link}", link_url(link)), user=user, kind="auto", person_id=person_id, item_id=item_id)
        if m is not None:
            link.sent_at = utcnow()
    emit(session, "survey.sent", "surveys", survey.id, {"link_id": str(link.id), "person_id": str(person_id) if person_id else None})
    return link


def _score(q: dict, v):
    try:
        n = int(v)
    except (TypeError, ValueError):
        raise Conflict(f"پاسخ «{q['label']}» نامعتبر است")
    lo, hi = (0, 10) if q["type"] == "nps" else (1, 5)
    if not lo <= n <= hi:
        raise Conflict(f"پاسخ «{q['label']}» باید بین {lo} و {hi} باشد")
    return n


async def submit(session, token: str, answers: dict) -> SurveyResponse:
    link = (await session.execute(select(SurveyLink).where(SurveyLink.token == token).with_for_update())).scalar_one_or_none()
    if link is None:
        raise Conflict("این پیوند معتبر نیست")
    if link.used_at is not None:
        raise Conflict("شما قبلاً به این نظرسنجی پاسخ داده‌اید")
    if link.expires_at and link.expires_at < utcnow():
        raise Conflict("مهلت این نظرسنجی تمام شده است")
    survey = await session.get(Survey, link.survey_id)
    if survey is None or not survey.active:
        raise Conflict("این نظرسنجی بسته شده است")
    clean, nps, csat, staff_rating, staff_id, comment = {}, None, None, None, link.staff_user_id, None
    for q in survey.questions:
        v = answers.get(q["id"])
        if v in (None, "", []):
            if q["required"]:
                raise Conflict(f"به «{q['label']}» پاسخ دهید")
            continue
        t = q["type"]
        if t in ("nps", "csat"):
            n = _score(q, v)
            clean[q["id"]] = n
            if t == "nps" and nps is None:
                nps = n
            if t == "csat" and csat is None:
                csat = n
        elif t == "single":
            if str(v) not in q["options"]:
                raise Conflict(f"گزینه‌ی «{q['label']}» معتبر نیست")
            clean[q["id"]] = str(v)
        elif t == "multi":
            vs = [str(x) for x in (v if isinstance(v, list) else [v])]
            if any(x not in q["options"] for x in vs):
                raise Conflict(f"گزینه‌ی «{q['label']}» معتبر نیست")
            clean[q["id"]] = vs
        elif t == "text":
            clean[q["id"]] = str(v)[:2000]
            comment = comment or clean[q["id"]]
        elif t == "staff":
            if not isinstance(v, dict):
                raise Conflict("ارزیابی همکار نامعتبر است")
            rating = _score({"label": q["label"], "type": "csat"}, v.get("rating"))
            uid = v.get("user_id") or (q["staff_user_ids"][0] if len(q["staff_user_ids"]) == 1 else None) or (str(staff_id) if staff_id else None)
            if q["staff_user_ids"] and uid not in q["staff_user_ids"]:
                raise Conflict("همکار انتخاب‌شده معتبر نیست")
            if uid is None:
                raise Conflict("همکار مورد ارزیابی را انتخاب کنید")
            staff_id, staff_rating = uuid.UUID(str(uid)), rating
            clean[q["id"]] = {"user_id": str(staff_id), "rating": rating}
    low = any(s is not None and s <= survey.low_score_threshold for s in (csat, staff_rating))
    r = SurveyResponse(survey_id=survey.id, link_id=link.id, person_id=link.person_id, item_id=link.item_id, ticket_item_id=link.ticket_item_id,
                       staff_user_id=staff_id, answers=clean, nps=nps, csat=csat, staff_rating=staff_rating, comment=comment, low_score=low)
    session.add(r)
    link.used_at = utcnow()
    await session.flush()
    if survey.reward_points and link.person_id:
        from app.modules.club import service as club
        from app.modules.club.models import ClubMember
        m = (await session.execute(select(ClubMember).where(ClubMember.person_id == link.person_id, ClubMember.status == "active"))).scalar_one_or_none()
        if m is not None:
            await club.award(session, m, "survey", str(r.id), points=survey.reward_points, note=f"پاداش نظرسنجی «{survey.name}»")
    if low:
        r.followup_item_id = await _open_followup(session, survey, r)
    emit(session, "survey.responded", "survey_responses", r.id, {"survey_id": str(survey.id), "nps": nps, "csat": csat, "staff_rating": staff_rating, "low": low})
    return r


async def _followup_pipeline(session):
    from app.modules.pipelines import service as pipe_svc
    from app.modules.pipelines.models import Pipeline
    pl = (await session.execute(select(Pipeline).where(Pipeline.kind == "case", Pipeline.name == FOLLOWUP_PIPELINE))).scalars().first()
    if pl is None:
        pl = await pipe_svc.save_pipeline(session, kind="case", name=FOLLOWUP_PIPELINE, stages_in=[
            pipe_svc.StageIn(name="جدید"), pipe_svc.StageIn(name="در حال پیگیری"), pipe_svc.StageIn(name="پیگیری شد")])
    return pl


async def _open_followup(session, survey: Survey, r: SurveyResponse):
    """A low score opens a case for the rated colleague's manager (falls back to the colleague, then to assignment rules)."""
    from app.modules.pipelines import service as pipe_svc
    pl = await _followup_pipeline(session)
    staff = await session.get(User, r.staff_user_id) if r.staff_user_id else None
    manager = await modset.manager_of(session, r.staff_user_id) if r.staff_user_id else None
    owner = manager or (staff.id if staff else None)
    score = r.staff_rating if r.staff_rating is not None else r.csat
    title = f"نارضایتی مشتری{' از ' + staff.full_name if staff else ''} (امتیاز {score})"
    desc = f"نظرسنجی «{survey.name}»\n" + (f"توضیح مشتری: {r.comment}" if r.comment else "")
    item, _ = await pipe_svc.create_item(session, kind="case", title=title, pipeline_id=pl.id, user=None, owner_id=owner, person_id=r.person_id,
                                         description=desc.strip())
    await modset.notify_users(session, [owner], "مشتری ناراضی", title, f"/cases/{item.id}", "assigned_to_me")
    return item.id


# ------------------------------------------------------------------ reports

async def results(session, survey_id=None, start: date | None = None, end: date | None = None) -> dict:
    from app.shared import jalali
    stmt = select(SurveyResponse)
    if survey_id:
        stmt = stmt.where(SurveyResponse.survey_id == survey_id)
    if start and end:
        lo, hi = jalali.local_range_utc(start, end)
        stmt = stmt.where(SurveyResponse.submitted_at >= lo, SurveyResponse.submitted_at < hi)
    rows = (await session.execute(stmt)).scalars().all()
    nps_vals = [r.nps for r in rows if r.nps is not None]
    csat_vals = [r.csat for r in rows if r.csat is not None]
    pro = sum(1 for n in nps_vals if n >= 9)
    det = sum(1 for n in nps_vals if n <= 6)
    names = dict((await session.execute(select(User.id, User.full_name))).all())
    by_staff: dict = {}
    for r in rows:
        if r.staff_user_id and r.staff_rating is not None:
            d = by_staff.setdefault(r.staff_user_id, [])
            d.append(r.staff_rating)
    return {"responses": len(rows), "nps": round((pro - det) / len(nps_vals) * 100, 1) if nps_vals else None,
            "promoters": pro, "detractors": det, "passives": len(nps_vals) - pro - det,
            "csat_avg": round(sum(csat_vals) / len(csat_vals), 2) if csat_vals else None,
            "staff": [{"user_id": u, "name": names.get(u, "؟"), "count": len(v), "avg": round(sum(v) / len(v), 2), "low": sum(1 for x in v if x <= 2)}
                      for u, v in sorted(by_staff.items(), key=lambda kv: sum(kv[1]) / len(kv[1]))]}


async def unhappy_by_staff(session, start: date, end: date) -> list[dict]:
    """Dashboard widget «تعداد مشتری ناراضی از همکاران»: responses with rating <= 2 per rated colleague."""
    from app.shared import jalali
    lo, hi = jalali.local_range_utc(start, end)
    rows = (await session.execute(select(SurveyResponse.staff_user_id, func.count()).where(
        SurveyResponse.staff_rating <= 2, SurveyResponse.submitted_at >= lo, SurveyResponse.submitted_at < hi)
        .group_by(SurveyResponse.staff_user_id))).all()
    names = dict((await session.execute(select(User.id, User.full_name))).all())
    return sorted(({"user": names.get(u, "بدون همکار"), "count": n} for u, n in rows), key=lambda x: -x["count"])


async def ensure_default_csat(session) -> Survey:
    s = (await session.execute(select(Survey).where(Survey.is_default_csat.is_(True)))).scalars().first()
    if s is None:
        s = Survey(name="رضایت از پشتیبانی", is_default_csat=True, reward_points=0, questions=[
            {"id": "csat", "type": "csat", "label": "از پاسخ‌گویی پشتیبانی چقدر راضی بودید؟", "required": True, "options": [], "staff_user_ids": []},
            {"id": "comment", "type": "text", "label": "اگر نکته‌ای دارید بنویسید", "required": False, "options": [], "staff_user_ids": []}])
        session.add(s)
        await session.flush()
    return s
