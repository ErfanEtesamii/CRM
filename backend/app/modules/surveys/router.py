"""Module 12.2 API."""
import uuid
from datetime import date

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import db, require
from app.modules.common import bad, nf, public_call
from app.modules.identity.service import Conflict
from app.modules.surveys import service as svc
from app.modules.surveys.models import Survey, SurveyLink, SurveyResponse

router = APIRouter(prefix="/surveys", tags=["surveys"])
public = APIRouter(prefix="/survey-public", tags=["survey-public"])
MANAGE = require("surveys.manage")


class SurveyIn(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    questions: list[dict]
    thank_you: str | None = None
    reward_points: int = Field(default=0, ge=0, le=100000)
    sms_text: str | None = None
    low_score_threshold: int = Field(default=2, ge=0, le=4)
    active: bool = True


def _dto(s: Survey) -> dict:
    return {"id": s.id, "name": s.name, "questions": s.questions, "thank_you": s.thank_you, "reward_points": s.reward_points, "sms_text": s.sms_text,
            "low_score_threshold": s.low_score_threshold, "active": s.active, "is_default_csat": s.is_default_csat}


@router.get("")
async def list_surveys(user=Depends(MANAGE), session: AsyncSession = Depends(db)):
    return [_dto(s) for s in (await session.execute(select(Survey).order_by(Survey.created_at.desc()))).scalars()]


@router.post("", status_code=201)
async def create_survey(body: SurveyIn, user=Depends(MANAGE), session: AsyncSession = Depends(db)):
    try:
        s = Survey(name=body.name, questions=svc.validate_questions(body.questions), reward_points=body.reward_points,
                   low_score_threshold=body.low_score_threshold, active=body.active)
    except Conflict as e:
        raise bad(e)
    if body.thank_you:
        s.thank_you = body.thank_you
    if body.sms_text:
        if "{link}" not in body.sms_text:
            raise bad(Conflict("متن پیامک باید {link} را داشته باشد"))
        s.sms_text = body.sms_text
    session.add(s)
    await session.commit()
    return _dto(s)


@router.put("/{sid}")
async def update_survey(sid: uuid.UUID, body: SurveyIn, user=Depends(MANAGE), session: AsyncSession = Depends(db)):
    s = await session.get(Survey, sid)
    if s is None:
        raise nf("نظرسنجی پیدا نشد")
    try:
        s.questions = svc.validate_questions(body.questions)
    except Conflict as e:
        raise bad(e)
    s.name, s.reward_points, s.low_score_threshold, s.active = body.name, body.reward_points, body.low_score_threshold, body.active
    if body.thank_you:
        s.thank_you = body.thank_you
    if body.sms_text:
        if "{link}" not in body.sms_text:
            raise bad(Conflict("متن پیامک باید {link} را داشته باشد"))
        s.sms_text = body.sms_text
    await session.commit()
    return _dto(s)


class SendIn(BaseModel):
    person_id: uuid.UUID
    item_id: uuid.UUID | None = None
    staff_user_id: uuid.UUID | None = None


@router.post("/{sid}/send")
async def send(sid: uuid.UUID, body: SendIn, user=Depends(MANAGE), session: AsyncSession = Depends(db)):
    s = await session.get(Survey, sid)
    if s is None:
        raise nf("نظرسنجی پیدا نشد")
    try:
        link = await svc.send(session, s, person_id=body.person_id, item_id=body.item_id, staff_user_id=body.staff_user_id, user=user)
    except Conflict as e:
        raise bad(e)
    await session.commit()
    return {"link": svc.link_url(link), "sms_sent": link.sent_at is not None}


@router.get("/results")
async def results(survey_id: uuid.UUID | None = None, start: date | None = None, end: date | None = None, user=Depends(MANAGE),
                  session: AsyncSession = Depends(db)):
    return await svc.results(session, survey_id, start, end)


@router.get("/{sid}/responses")
async def responses(sid: uuid.UUID, limit: int = 100, user=Depends(MANAGE), session: AsyncSession = Depends(db)):
    rows = (await session.execute(select(SurveyResponse).where(SurveyResponse.survey_id == sid).order_by(SurveyResponse.submitted_at.desc()).limit(min(limit, 500)))).scalars()
    return [{"id": r.id, "at": r.submitted_at, "person_id": r.person_id, "staff_user_id": r.staff_user_id, "nps": r.nps, "csat": r.csat,
             "staff_rating": r.staff_rating, "comment": r.comment, "low": r.low_score, "followup_item_id": r.followup_item_id, "answers": r.answers} for r in rows]


# ------------------------------------------------------------------ public

class AnswerIn(BaseModel):
    answers: dict = {}


@public.get("/{token}")
async def public_get(token: str):
    async def fn(session):
        link = (await session.execute(select(SurveyLink).where(SurveyLink.token == token))).scalar_one_or_none()
        if link is None:
            raise nf("این پیوند معتبر نیست")
        s = await session.get(Survey, link.survey_id)
        from app.core.base import utcnow
        if link.used_at is not None:
            return {"state": "used", "thank_you": s.thank_you}
        if (link.expires_at and link.expires_at < utcnow()) or not s.active:
            return {"state": "expired"}
        from app.modules.identity.models import User
        questions = []
        for q in s.questions:
            q = dict(q)
            if q["type"] == "staff":
                ids = [uuid.UUID(u) for u in q["staff_user_ids"]] or ([link.staff_user_id] if link.staff_user_id else [])
                q["staff"] = [{"id": str(u.id), "name": u.full_name} for u in (await session.execute(select(User).where(User.id.in_(ids)))).scalars()] if ids else []
            q.pop("staff_user_ids", None)
            questions.append(q)
        return {"state": "open", "name": s.name, "questions": questions}
    return await public_call(fn, "نظرسنجی")


@public.post("/{token}")
async def public_submit(token: str, body: AnswerIn):
    async def fn(session):
        r = await svc.submit(session, token, body.answers)
        s = await session.get(Survey, r.survey_id)
        return {"ok": True, "thank_you": s.thank_you}
    return await public_call(fn, "نظرسنجی")
