"""Panel API: connections («پنل API»), engine settings and control («اتوماسیون سفارشات»), order webhook."""
import hmac
import secrets
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.base import utcnow
from app.core.config import get_settings
from app.core.context import Actor, current_tenant_id, set_actor, set_tenant
from app.core.db import sessionmaker
from app.core.deps import db, require
from app.core.secrets import decrypt_json, encrypt_json
from app.modules.identity.models import User
from app.modules.ordersync import bootstrap, service, webhook
from app.modules.ordersync.catalog import PROVIDERS, missing_fields
from app.modules.ordersync.models import ApiConnection
from app.modules.pipelines.models import PipelineItem
from app.modules.sms.models import SmsLine

router = APIRouter(prefix="/ordersync", tags=["ordersync"])
public = APIRouter(tags=["ordersync-public"])
ADMIN = require("settings.manage")
SMS_LINE_NAME = "مدیر پیامک (پنل API)"


def _bad(message, status=400):
    return HTTPException(status, detail={"code": "invalid", "message": message})


# ---------------- connections ----------------

def _connection_out(provider: str, conn: ApiConnection | None) -> dict:
    spec = PROVIDERS[provider]
    config = decrypt_json(conn.config_enc) if conn else {}
    fields = [{"key": key, "label": label, "kind": kind, "default": default,
               "value": "" if kind == "secret" else config.get(key, default),
               "has_value": bool(config.get(key))} for key, label, kind, _env, default in spec["fields"]]
    return {"provider": provider, "title": spec["title"], "group": spec["group"], "note": spec["note"],
            "enabled": bool(conn and conn.enabled), "missing": missing_fields(provider, config), "fields": fields}


@router.get("/connections")
async def list_connections(user=Depends(ADMIN), session: AsyncSession = Depends(db)):
    have = await service.connections(session)
    return [_connection_out(p, have.get(p)) for p in PROVIDERS]


class ConnectionIn(BaseModel):
    enabled: bool = False
    config: dict[str, str] = {}
    clear: list[str] = []        # secret fields to erase


async def _sync_sms_line(session, config: dict, enabled: bool):
    """Modir Payamak entered once in the panel also works as a CRM SMS line."""
    line = (await session.execute(select(SmsLine).where(
        SmsLine.tenant_id == current_tenant_id(), SmsLine.name == SMS_LINE_NAME))).scalars().first()
    if line is None:
        if not (enabled and config.get("token") and config.get("from_number")):
            return
        has_default = (await session.execute(select(SmsLine.id).where(
            SmsLine.tenant_id == current_tenant_id(), SmsLine.is_default.is_(True)).limit(1))).first()
        line = SmsLine(name=SMS_LINE_NAME, driver="panel_modirpayamak", is_default=not has_default)
        session.add(line)
    line.number = config.get("from_number") or line.number
    line.driver_config = {"api_key": config.get("token", ""), "sender": config.get("from_number", "")}
    line.active = enabled


@router.put("/connections/{provider}")
async def save_connection(provider: str, body: ConnectionIn, user=Depends(ADMIN), session: AsyncSession = Depends(db)):
    if provider not in PROVIDERS:
        raise _bad("سرویس ناشناخته", 404)
    keys = {f[0] for f in PROVIDERS[provider]["fields"]}
    conn = (await service.connections(session)).get(provider)
    if conn is None:
        conn = ApiConnection(provider=provider)
        session.add(conn)
    config = decrypt_json(conn.config_enc)
    for key, value in body.config.items():
        kind = next((f[2] for f in PROVIDERS[provider]["fields"] if f[0] == key), None)
        if key not in keys or (kind == "secret" and not value.strip()):
            continue
        config[key] = value.strip()
    for key in body.clear:
        config.pop(key, None)
    if body.enabled and (missing := missing_fields(provider, config)):
        raise _bad("برای فعال‌سازی این موارد لازم است: " + "، ".join(missing))
    conn.config_enc, conn.enabled = encrypt_json(config), body.enabled
    if provider == "modirpayamak":
        await _sync_sms_line(session, config, body.enabled)
    await session.commit()
    return _connection_out(provider, conn)


# ---------------- engine settings and control ----------------

@router.get("/settings")
async def get_engine_settings(user=Depends(ADMIN), session: AsyncSession = Depends(db)):
    cfg = service.mask_settings(await service.settings_of(session))
    users = (await session.execute(select(User).where(
        User.tenant_id == current_tenant_id(), User.is_active.is_(True), User.deleted_at.is_(None))
        .order_by(User.full_name))).scalars()
    out = {"settings": cfg, "users": [{"id": str(u.id), "name": u.full_name} for u in users]}
    await session.commit()
    return out


class SettingsIn(BaseModel):
    poll_interval: int | None = None
    dry_run: bool | None = None
    deal_poll: bool | None = None
    digikala_warehouse: bool | None = None
    owner_id: str | None = None
    telegram: dict | None = None
    bale: dict | None = None
    express: dict | None = None
    customer_sms: dict | None = None
    extra_env: dict[str, str] | None = None
    ui: dict | None = None
    checklist: dict | None = None


@router.put("/settings")
async def put_engine_settings(body: SettingsIn, user=Depends(ADMIN), session: AsyncSession = Depends(db)):
    try:
        cfg = await service.save_settings(session, body.model_dump(exclude_none=True))
    except (ValueError, TypeError, AttributeError) as e:
        raise _bad(str(e)) from None
    await session.commit()
    return {"settings": service.mask_settings(cfg)}


@router.get("/status")
async def status(user=Depends(ADMIN), session: AsyncSession = Depends(db)):
    row = await bootstrap.state_row(session)
    _, warnings = await service.build_env(session)
    source = func.split_part(PipelineItem.external_ref, ":", 1)
    counts = await session.execute(select(source, func.count(), func.max(PipelineItem.created_at)).where(
        PipelineItem.tenant_id == current_tenant_id(), PipelineItem.kind == "deal",
        PipelineItem.external_ref.like("%:%"), PipelineItem.deleted_at.is_(None)).group_by(source))
    alive = bool(row.heartbeat_at and utcnow() - row.heartbeat_at < timedelta(seconds=60))
    out = {"enabled": row.enabled, "runner_alive": alive,
           "running": alive and bool((row.status or {}).get("running")),
           "heartbeat_at": row.heartbeat_at.isoformat() if row.heartbeat_at else None,
           "last_exit": (row.status or {}).get("last_exit"), "warnings": warnings, "log": row.log_tail or "",
           "sources": [{"source": s, "count": n, "last_at": at.isoformat()} for s, n, at in counts]}
    await session.commit()
    return out


@router.post("/{action}")
async def control(action: str, user=Depends(ADMIN), session: AsyncSession = Depends(db)):
    if action not in ("start", "stop", "restart"):
        raise _bad("دستور ناشناخته", 404)
    row = await bootstrap.state_row(session)
    if action == "restart":
        row.restart_nonce += 1
    else:
        row.enabled = action == "start"
    await session.commit()
    return {"enabled": row.enabled}


# ---------------- generic order webhook ----------------

def _webhook_url(token: str) -> str:
    return f"{get_settings().public_base_url.rstrip('/')}/api/v1/hooks/orders/{token}"


@router.get("/webhook")
async def webhook_info(user=Depends(ADMIN), session: AsyncSession = Depends(db)):
    token = decrypt_json((await bootstrap.state_row(session)).webhook_token_enc)["t"]
    await session.commit()
    return {"url": _webhook_url(token)}


@router.post("/webhook/rotate")
async def webhook_rotate(user=Depends(ADMIN), session: AsyncSession = Depends(db)):
    row = await bootstrap.state_row(session)
    token = secrets.token_urlsafe(32)
    row.webhook_token_enc = encrypt_json({"t": token})
    await session.commit()
    return {"url": _webhook_url(token)}


@public.post("/hooks/orders/{token}")
async def order_hook(token: str, order: webhook.Order):
    set_tenant(get_settings().default_tenant_id)
    set_actor(Actor(type="api", name=f"وبهوک سفارش: {order.source}"))
    async with sessionmaker()() as session:
        row = await bootstrap.state_row(session)
        expected = decrypt_json(row.webhook_token_enc).get("t", "")
        if not expected or not hmac.compare_digest(token.encode(), expected.encode()):
            raise _bad("کلید نامعتبر است", 401)
        out = await webhook.store(session, order)
        await session.commit()
    return out
