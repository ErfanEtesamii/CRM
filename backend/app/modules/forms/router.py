"""Module 12.1 API: builder (staff) + public submit/embed/webhook."""
import secrets
import uuid

from fastapi import APIRouter, Depends, Header, Request
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.deps import client_ip, db, require
from app.modules.common import bad, nf, public_call
from app.modules.forms import service as svc
from app.modules.forms.models import FormSubmission, WebForm
from app.modules.identity.service import Conflict
from app.modules.pipelines.models import Pipeline

router = APIRouter(prefix="/forms", tags=["forms"])
public = APIRouter(prefix="/forms-public", tags=["forms-public"])
MANAGE = require("forms.manage")


class FormIn(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    fields: list[dict]
    target: dict = {}
    owner_rule: dict = {}
    tags: list[uuid.UUID] = []
    source_id: uuid.UUID | None = None
    success_message: str | None = None
    redirect_url: str | None = None
    notify_user_ids: list[uuid.UUID] = []
    club_join: bool = False
    captcha: dict = {}
    confirmation_sms: str | None = None
    webhook_mapping: dict = {}
    active: bool = True


def _dto(f: WebForm, counts: dict | None = None) -> dict:
    base = get_settings().public_base_url.rstrip("/")
    return {"id": f.id, "name": f.name, "fields": f.fields, "target": f.target, "owner_rule": f.owner_rule, "tags": f.tags, "source_id": f.source_id,
            "success_message": f.success_message, "redirect_url": f.redirect_url, "notify_user_ids": f.notify_user_ids, "club_join": f.club_join,
            "captcha": f.captcha, "confirmation_sms": f.confirmation_sms, "webhook_mapping": f.webhook_mapping, "active": f.active,
            "share_link": f"{base}/f/{f.id}", "embed_code": f'<script src="{base}/api/v1/forms-public/{f.id}/embed.js" async></script>',
            "webhook_url": f"{base}/api/v1/forms-public/{f.id}/webhook", "webhook_secret": f.webhook_secret, "submissions": (counts or {}).get(f.id, 0)}


async def _check_target(session, target: dict) -> dict:
    kind = (target or {}).get("kind")
    if kind not in ("case", "deal"):
        raise Conflict("مقصد فرم را (کارت یا معامله) انتخاب کنید")
    pl = await session.get(Pipeline, uuid.UUID(str(target.get("pipeline_id")))) if target.get("pipeline_id") else None
    if pl is None or pl.kind != kind:
        raise Conflict("کاریز انتخاب‌شده با نوع مقصد نمی‌خواند")
    return {"kind": kind, "pipeline_id": str(pl.id), "stage_id": str(target["stage_id"]) if target.get("stage_id") else None}


@router.get("")
async def list_forms(user=Depends(MANAGE), session: AsyncSession = Depends(db)):
    rows = (await session.execute(select(WebForm).order_by(WebForm.created_at.desc()))).scalars().all()
    counts = dict((await session.execute(select(FormSubmission.form_id, func.count()).where(FormSubmission.status == "ok").group_by(FormSubmission.form_id))).all())
    return [_dto(f, counts) for f in rows]


@router.post("", status_code=201)
async def create_form(body: FormIn, user=Depends(MANAGE), session: AsyncSession = Depends(db)):
    try:
        f = WebForm(name=body.name, fields=svc.validate_definition(body.fields), target=await _check_target(session, body.target), owner_rule=body.owner_rule,
                    tags=body.tags, source_id=body.source_id, redirect_url=body.redirect_url, notify_user_ids=body.notify_user_ids,
                    club_join=body.club_join, captcha=body.captcha, confirmation_sms=body.confirmation_sms, webhook_mapping=body.webhook_mapping,
                    active=body.active, created_by=user.id, webhook_secret=secrets.token_urlsafe(24))
        if body.success_message:
            f.success_message = body.success_message
        session.add(f)
        await session.flush()
    except Conflict as e:
        raise bad(e)
    await session.commit()
    return _dto(f)


@router.put("/{fid}")
async def update_form(fid: uuid.UUID, body: FormIn, user=Depends(MANAGE), session: AsyncSession = Depends(db)):
    f = await session.get(WebForm, fid)
    if f is None:
        raise nf("فرم پیدا نشد")
    try:
        f.name, f.fields, f.target = body.name, svc.validate_definition(body.fields), await _check_target(session, body.target)
    except Conflict as e:
        raise bad(e)
    for k in ("owner_rule", "tags", "source_id", "redirect_url", "notify_user_ids", "club_join", "captcha", "confirmation_sms", "webhook_mapping", "active"):
        setattr(f, k, getattr(body, k))
    if body.success_message:
        f.success_message = body.success_message
    await session.commit()
    return _dto(f)


@router.delete("/{fid}", status_code=204)
async def delete_form(fid: uuid.UUID, user=Depends(MANAGE), session: AsyncSession = Depends(db)):
    f = await session.get(WebForm, fid)
    if f is None:
        raise nf("فرم پیدا نشد")
    await session.delete(f)
    await session.commit()


@router.post("/{fid}/rotate-secret")
async def rotate_secret(fid: uuid.UUID, user=Depends(MANAGE), session: AsyncSession = Depends(db)):
    f = await session.get(WebForm, fid)
    if f is None:
        raise nf("فرم پیدا نشد")
    f.webhook_secret = secrets.token_urlsafe(24)
    await session.commit()
    return {"webhook_secret": f.webhook_secret}


@router.get("/{fid}/submissions")
async def submissions(fid: uuid.UUID, limit: int = 50, user=Depends(MANAGE), session: AsyncSession = Depends(db)):
    rows = (await session.execute(select(FormSubmission).where(FormSubmission.form_id == fid).order_by(FormSubmission.created_at.desc()).limit(min(limit, 200)))).scalars().all()
    return [{"id": r.id, "created_at": r.created_at, "status": r.status, "reason": r.reason, "payload": r.payload, "utm": r.utm, "referrer": r.referrer,
             "person_id": r.person_id, "item_id": r.item_id} for r in rows]


# ------------------------------------------------------------------ public

class SubmitIn(BaseModel):
    values: dict = {}
    client_id: str | None = Field(default=None, max_length=80)
    elapsed_seconds: float | None = None
    website: str | None = None          # honeypot: real users never see or fill it
    utm: dict = {}
    referrer: str | None = None


async def _form(session, fid) -> WebForm:
    f = await session.get(WebForm, fid)
    if f is None or not f.active:
        raise nf("این فرم وجود ندارد یا غیرفعال است")
    return f


@public.get("/{fid}")
async def definition(fid: uuid.UUID):
    async def fn(session):
        return svc.public_definition(await _form(session, fid))
    return await public_call(fn)


@public.post("/{fid}/submit")
async def submit(fid: uuid.UUID, body: SubmitIn, request: Request):
    async def fn(session):
        f = await _form(session, fid)
        sub = await svc.submit(session, f, body.values, ip=client_ip(request), utm=body.utm, referrer=body.referrer or request.headers.get("referer"),
                               client_id=body.client_id, elapsed_seconds=body.elapsed_seconds, honeypot=body.website)
        return {"ok": True, "message": f.success_message, "redirect_url": f.redirect_url, "id": str(sub.id)}
    return await public_call(fn)


@public.post("/{fid}/webhook")
async def webhook(fid: uuid.UUID, request: Request, x_form_secret: str | None = Header(default=None)):
    """Gravity Forms / Porsline / n8n post JSON here; the mapping screen decides which JSON key feeds which field."""
    body = await request.json()
    if not isinstance(body, dict):
        raise bad(Conflict("بدنه‌ی درخواست باید JSON شیء باشد"), 422)

    async def fn(session):
        f = await _form(session, fid)
        if not f.webhook_secret or not x_form_secret or not secrets.compare_digest(f.webhook_secret, x_form_secret):
            from fastapi import HTTPException
            raise HTTPException(401, detail={"code": "bad_secret", "message": "کلید وبهوک درست نیست"})
        values = svc.map_webhook(f, body)
        sub = await svc.submit(session, f, values, ip=client_ip(request), utm=body.get("utm") if isinstance(body.get("utm"), dict) else {},
                               referrer=body.get("referrer"), client_id=str(body.get("entry_id") or body.get("client_id") or "") or None)
        return {"ok": True, "id": str(sub.id)}
    return await public_call(fn, "وبهوک فرم")


@public.get("/{fid}/embed.js", response_class=PlainTextResponse)
async def embed(fid: uuid.UUID):
    base = get_settings().public_base_url.rstrip("/")
    js = ("(function(){var d=document,s=d.currentScript,f=d.createElement('iframe');"
          f"f.src='{base}/f/{fid}?embed=1&ref='+encodeURIComponent(location.href);"
          "f.style.cssText='width:100%;min-height:520px;border:0';f.setAttribute('title','form');"
          "s.parentNode.insertBefore(f,s);window.addEventListener('message',function(e){"
          "if(e.data&&e.data.farazFormHeight){f.style.height=e.data.fazrazFormHeight+'px'}});})();")
    return PlainTextResponse(js, media_type="application/javascript")
