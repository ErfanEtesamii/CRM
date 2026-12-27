"""Module 1 API: auth, users, roles, visibility groups, teams, security, sessions, audit."""
from datetime import datetime
import re
import uuid

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import ACTOR_BADGES, sentence
from app.core.base import utcnow
from app.core.deps import client_ip, current_user, db, require
from app.core.events import emit
from app.core.security import hash_password, valid_cidr
from app.core.visibility import can
from app.modules.identity import service as svc
from app.modules.identity.models import (AuditLog, Role, Team, TeamMember, User, UserSession, VisibilityGroup,
                                         VISIBILITY_ENTITIES, VISIBILITY_LABELS, VISIBILITY_LEVELS)
from app.modules.identity.permissions import PERMISSIONS
from app.modules.identity.schemas import *  # noqa: F403
from app.shared.storage import storage

router = APIRouter()


# ---------- auth ----------

@router.post("/auth/login", response_model=TokenOut, tags=["auth"])
async def login(body: LoginIn, request: Request, session: AsyncSession = Depends(db)):
    t = await svc.login(session, body.email, body.password, client_ip(request), request.headers.get("user-agent"))
    return TokenOut(access_token=t.access_token, refresh_token=t.refresh_token)


@router.post("/auth/refresh", response_model=TokenOut, tags=["auth"])
async def refresh(body: RefreshIn, request: Request, session: AsyncSession = Depends(db)):
    t = await svc.refresh(session, body.refresh_token, client_ip(request), request.headers.get("user-agent"))
    return TokenOut(access_token=t.access_token, refresh_token=t.refresh_token)


@router.post("/auth/logout", tags=["auth"])
async def logout(request: Request, user=Depends(current_user), session: AsyncSession = Depends(db)):
    await svc.logout(session, request.state.session_family)
    return {"ok": True}


@router.get("/auth/me", response_model=MeOut, tags=["auth"])
async def me(user=Depends(current_user)):
    perms = list(PERMISSIONS) if user.role.is_owner else user.role.permissions
    return MeOut.model_validate({**UserOut.model_validate(user).model_dump(), "permissions": perms,
                                 "settings": user.settings or {}})


@router.get("/auth/companies", tags=["auth"])
async def my_companies(user=Depends(current_user), session: AsyncSession = Depends(db)):
    """Every active tenant («شرکت») the signed-in email also has an account in, for the company switcher."""
    rows = await svc.sibling_companies(session, user.email)
    return [{"tenant_id": str(r["tenant_id"]), "tenant_name": r["tenant_name"],
             "is_current": r["tenant_id"] == user.tenant_id} for r in rows]


@router.post("/auth/switch-company/{tenant_id}", response_model=TokenOut, tags=["auth"])
async def switch_company(tenant_id: uuid.UUID, request: Request, user=Depends(current_user),
                         session: AsyncSession = Depends(db)):
    t = await svc.switch_company(session, user.email, tenant_id, client_ip(request), request.headers.get("user-agent"))
    await session.commit()
    return TokenOut(access_token=t.access_token, refresh_token=t.refresh_token)


@router.patch("/auth/me/settings", tags=["auth"])
async def update_my_settings(body: dict, user=Depends(current_user), session: AsyncSession = Depends(db)):
    allowed = {"columns", "default_pipeline", "theme", "notify_channels", "menu"}
    user.settings = {**(user.settings or {}), **{k: v for k, v in body.items() if k in allowed}}
    await session.merge(user)
    await session.commit()
    return user.settings


# ---------- users ----------

# There is one owner. Only they can change their account, and nobody else sees more of it than name, photo and role.

def _guard_owner(viewer, target: User):
    if target.role.is_owner and viewer.id != target.id:
        raise HTTPException(403, "اکانت مالک را فقط خود مالک می‌تواند تغییر دهد")


def _refuse_deleted(target: User):
    if target.deleted_at:
        raise HTTPException(409, "این کاربر حذف شده است؛ اول او را بازگردانید")


def _refuse_owner_role(role: Role):
    if role.is_owner:
        raise HTTPException(403, "سیستم فقط یک مالک دارد")


async def _hidden_owners(session, viewer) -> list[User]:
    return [] if viewer.role.is_owner else await svc.owners(session)


def _public(u: User, viewer) -> UserOut:
    out = UserOut.model_validate(u)
    if u.role.is_owner and not viewer.role.is_owner:
        out = out.model_copy(update={"email": "", "mobile": None, "code": None, "last_login_at": None,
                                     "visibility_group_id": None})
    return out


@router.get("/users", response_model=list[UserOut], tags=["users"])
async def list_users(user=Depends(current_user), session: AsyncSession = Depends(db)):
    rows = (await session.execute(select(User).where(User.tenant_id == user.tenant_id).order_by(User.code))
            ).scalars().all()
    return [_public(u, user) for u in rows]


@router.post("/users", response_model=UserOut, tags=["users"])
async def invite_user(body: UserCreate, user=Depends(require("users.manage")), session: AsyncSession = Depends(db)):
    role = await session.get(Role, body.role_id)
    if role is None:
        raise HTTPException(404, "نقش پیدا نشد")
    _refuse_owner_role(role)
    u = await svc.create_user(session, body.email, body.full_name, body.password, role, body.mobile,
                              body.visibility_group_id)
    await session.commit()
    return u


@router.patch("/users/{user_id}", response_model=UserOut, tags=["users"])
async def update_user(user_id: uuid.UUID, body: UserUpdate, user=Depends(require("users.manage")),
                      session: AsyncSession = Depends(db)):
    u = await session.get(User, user_id)
    if u is None:
        raise HTTPException(404, "کاربر پیدا نشد")
    _guard_owner(user, u)
    _refuse_deleted(u)
    data = body.model_dump(exclude_unset=True)
    if "role_id" in data and data["role_id"] != u.role_id:
        role = await session.get(Role, data.pop("role_id"))
        if role is None:
            raise HTTPException(404, "نقش پیدا نشد")
        _refuse_owner_role(role)
        await svc.set_role(session, u, role)
    data.pop("role_id", None)
    if "visibility_group_id" in data and data["visibility_group_id"] != u.visibility_group_id:
        if not can(user, "visibility.change"):
            raise HTTPException(403, "اجازه تغییر مجوز مشاهده را ندارید")
    for k, v in data.items():
        setattr(u, k, v)
    await session.commit()
    await session.refresh(u, ["role", "visibility_group"])
    return u


class PasswordSet(BaseModel):
    password: str = Field(min_length=8, max_length=128)


@router.post("/users/{user_id}/password", tags=["users"])
async def set_password(user_id: uuid.UUID, body: PasswordSet, user=Depends(require("users.manage")),
                       session: AsyncSession = Depends(db)):
    """Admin sets a user's password (imported accounts have none anyone knows); their open sessions are closed."""
    u = await session.get(User, user_id)
    if u is None or u.tenant_id != user.tenant_id:
        raise HTTPException(404, "کاربر پیدا نشد")
    _guard_owner(user, u)
    _refuse_deleted(u)
    u.password_hash = hash_password(body.password)
    if u.id != user.id:
        await session.execute(update(UserSession).where(UserSession.user_id == u.id, UserSession.revoked_at.is_(None))
                              .values(revoked_at=utcnow()))
    await session.commit()
    return {"ok": True}


# ---------- profile photos ----------

def _image_type(data: bytes) -> str | None:
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


async def _avatar_owner(session, user, user_id) -> User:
    if user_id != user.id and not can(user, "users.manage"):
        raise HTTPException(403, "اجازه تغییر عکس این کاربر را ندارید")
    u = await session.get(User, user_id)
    if u is None or u.tenant_id != user.tenant_id:
        raise HTTPException(404, "کاربر پیدا نشد")
    _guard_owner(user, u)
    _refuse_deleted(u)
    return u


def _drop_avatar(u: User):
    if u.avatar and u.avatar.startswith("/api/v1/avatars/"):
        storage().delete("avatars/" + u.avatar.rsplit("/", 1)[1])


@router.post("/users/{user_id}/avatar", tags=["users"])
async def set_avatar(user_id: uuid.UUID, file: UploadFile = File(...), user=Depends(current_user),
                     session: AsyncSession = Depends(db)):
    u = await _avatar_owner(session, user, user_id)
    data = await file.read(2_000_001)
    if len(data) > 2_000_000 or not _image_type(data):
        raise HTTPException(422, "عکس باید JPG یا PNG یا WebP و کمتر از ۲ مگابایت باشد")
    token = uuid.uuid4().hex
    storage().put(f"avatars/{token}", data)
    _drop_avatar(u)
    u.avatar = f"/api/v1/avatars/{token}"
    await session.commit()
    return {"avatar": u.avatar}


@router.delete("/users/{user_id}/avatar", tags=["users"])
async def remove_avatar(user_id: uuid.UUID, user=Depends(current_user), session: AsyncSession = Depends(db)):
    u = await _avatar_owner(session, user, user_id)
    _drop_avatar(u)
    u.avatar = None
    await session.commit()
    return {"avatar": None}


@router.get("/avatars/{token}", tags=["users"])
async def get_avatar(token: str):
    """No login: an <img> cannot send the bearer token. The address is random and changes with every upload."""
    if not re.fullmatch(r"[0-9a-f]{32}", token):
        raise HTTPException(404)
    try:
        data = storage().get(f"avatars/{token}")
    except OSError:
        raise HTTPException(404)
    return Response(data, media_type=_image_type(data), headers={"Cache-Control": "private, max-age=31536000, immutable",
                                                                 "X-Content-Type-Options": "nosniff"})


@router.get("/users/{user_id}/deactivation-preview", tags=["users"])
async def deactivation_preview(user_id: uuid.UUID, user=Depends(require("users.manage")),
                               session: AsyncSession = Depends(db)):
    u = await session.get(User, user_id)
    if u is None:
        raise HTTPException(404, "کاربر پیدا نشد")
    _guard_owner(user, u)
    return await svc.deactivation_preview(session, u)


@router.post("/users/{user_id}/deactivate", tags=["users"])
async def deactivate(user_id: uuid.UUID, body: DeactivateIn, user=Depends(require("users.manage")),
                     session: AsyncSession = Depends(db)):
    u = await session.get(User, user_id)
    if u is None:
        raise HTTPException(404, "کاربر پیدا نشد")
    _guard_owner(user, u)
    _refuse_deleted(u)
    moved = await svc.deactivate(session, u, body.target_user_id, body.per_entity)
    await session.commit()
    return {"moved": moved}


@router.post("/users/{user_id}/activate", tags=["users"])
async def activate(user_id: uuid.UUID, user=Depends(require("users.manage")), session: AsyncSession = Depends(db)):
    u = await session.get(User, user_id)
    if u is None or u.tenant_id != user.tenant_id:
        raise HTTPException(404, "کاربر پیدا نشد")
    _guard_owner(user, u)
    _refuse_deleted(u)
    u.is_active = True
    await session.commit()
    return {"ok": True}


@router.delete("/users/{user_id}", tags=["users"])
async def delete_user(user_id: uuid.UUID, user=Depends(require("users.manage")), session: AsyncSession = Depends(db)):
    """Removes a colleague who left from the lists. Nothing they did or own is deleted or reassigned."""
    u = await session.get(User, user_id)
    if u is None or u.tenant_id != user.tenant_id:
        raise HTTPException(404, "کاربر پیدا نشد")
    if u.role.is_owner:
        raise HTTPException(403, "اکانت مالک حذف نمی‌شود")
    if u.id == user.id:
        raise HTTPException(409, "اکانت خودتان را نمی‌توانید حذف کنید")
    if u.is_active:
        raise HTTPException(409, "اول کاربر را غیرفعال کنید")
    u.deleted_at = u.deleted_at or utcnow()
    await svc.revoke_user_sessions(session, u.id)
    await session.commit()
    return {"ok": True}


@router.post("/users/{user_id}/restore", tags=["users"])
async def restore_user(user_id: uuid.UUID, user=Depends(require("users.manage")), session: AsyncSession = Depends(db)):
    """Brings a deleted colleague back, still inactive."""
    u = await session.get(User, user_id)
    if u is None or u.tenant_id != user.tenant_id:
        raise HTTPException(404, "کاربر پیدا نشد")
    u.deleted_at = None
    await session.commit()
    return {"ok": True}


# ---------- roles ----------

@router.get("/permissions", tags=["roles"])
async def permissions(user=Depends(current_user)):
    return [{"key": k, "label": l, "description": d} for k, (l, d) in PERMISSIONS.items()]


@router.get("/roles", response_model=list[RoleOut], tags=["roles"])
async def list_roles(user=Depends(current_user), session: AsyncSession = Depends(db)):
    return (await session.execute(select(Role).where(Role.tenant_id == user.tenant_id).order_by(Role.created_at))
            ).scalars().all()


@router.post("/roles", response_model=RoleOut, tags=["roles"])
async def create_role(body: RoleIn, user=Depends(require("settings.manage")), session: AsyncSession = Depends(db)):
    r = Role(name=body.name, permissions=svc.validate_permissions(body.permissions), is_system=False)
    session.add(r)
    await session.commit()
    return r


@router.put("/roles/{role_id}", response_model=RoleOut, tags=["roles"])
async def update_role(role_id: uuid.UUID, body: RoleIn, user=Depends(require("settings.manage")),
                      session: AsyncSession = Depends(db)):
    r = await session.get(Role, role_id)
    if r is None:
        raise HTTPException(404, "نقش پیدا نشد")
    if r.is_owner:
        raise HTTPException(409, "دسترسی‌های نقش مالک قابل تغییر نیست")
    r.name = body.name
    r.permissions = svc.validate_permissions(body.permissions)
    emit(session, "role.changed", "roles", r.id, {"name": r.name})
    await session.commit()
    return r


@router.delete("/roles/{role_id}", tags=["roles"])
async def delete_role(role_id: uuid.UUID, user=Depends(require("settings.manage")), session: AsyncSession = Depends(db)):
    r = await session.get(Role, role_id)
    if r is None:
        raise HTTPException(404, "نقش پیدا نشد")
    if r.is_system:
        raise HTTPException(409, "نقش‌های سیستمی حذف نمی‌شوند")
    if (await session.execute(select(User.id).where(User.role_id == r.id))).first():
        raise HTTPException(409, "ابتدا کاربران این نقش را به نقش دیگری منتقل کنید")
    await session.delete(r)
    await session.commit()
    return {"ok": True}


# ---------- visibility groups ----------

@router.get("/visibility-groups", tags=["visibility"])
async def list_groups(user=Depends(current_user), session: AsyncSession = Depends(db)):
    groups = (await session.execute(select(VisibilityGroup).where(VisibilityGroup.tenant_id == user.tenant_id))
              ).scalars().all()
    return {"levels": VISIBILITY_LABELS, "entities": VISIBILITY_ENTITIES,
            "groups": [VisibilityGroupOut.model_validate(g) for g in groups]}


@router.post("/visibility-groups", response_model=VisibilityGroupOut, tags=["visibility"])
async def create_group(body: VisibilityGroupIn, user=Depends(require("visibility.change")),
                       session: AsyncSession = Depends(db)):
    try:
        body.check()
    except ValueError as e:
        raise HTTPException(422, f"سطح نامعتبر: {e}")
    g = VisibilityGroup(name=body.name, rules={e: body.rules.get(e, "owner_only") for e in VISIBILITY_ENTITIES})
    session.add(g)
    await session.commit()
    return g


@router.put("/visibility-groups/{gid}", response_model=VisibilityGroupOut, tags=["visibility"])
async def update_group(gid: uuid.UUID, body: VisibilityGroupIn, user=Depends(require("visibility.change")),
                       session: AsyncSession = Depends(db)):
    try:
        body.check()
    except ValueError as e:
        raise HTTPException(422, f"سطح نامعتبر: {e}")
    g = await session.get(VisibilityGroup, gid)
    g.name = body.name
    g.rules = {e: body.rules.get(e, g.rules.get(e, "owner_only")) for e in VISIBILITY_ENTITIES}
    await session.commit()
    return g


# ---------- teams ----------

async def _team_out(session, t: Team):
    members = (await session.execute(select(TeamMember).where(TeamMember.team_id == t.id))).scalars().all()
    return {"id": t.id, "name": t.name, "manager_user_id": t.manager_user_id, "description": t.description,
            "members": [{"user_id": m.user_id, "weight": m.weight} for m in members]}


@router.get("/teams", tags=["teams"])
async def list_teams(user=Depends(current_user), session: AsyncSession = Depends(db)):
    teams = (await session.execute(select(Team).where(Team.tenant_id == user.tenant_id))).scalars().all()
    return [await _team_out(session, t) for t in teams]


@router.post("/teams", tags=["teams"])
async def create_team(body: TeamIn, user=Depends(require("settings.manage")), session: AsyncSession = Depends(db)):
    t = Team(name=body.name, manager_user_id=body.manager_user_id, description=body.description)
    session.add(t)
    await session.flush()
    for m in body.members:
        session.add(TeamMember(team_id=t.id, user_id=m.user_id, weight=m.weight))
    await session.commit()
    return await _team_out(session, t)


@router.put("/teams/{tid}", tags=["teams"])
async def update_team(tid: uuid.UUID, body: TeamIn, user=Depends(require("settings.manage")),
                      session: AsyncSession = Depends(db)):
    t = await session.get(Team, tid)
    t.name, t.manager_user_id, t.description = body.name, body.manager_user_id, body.description
    await session.execute(delete(TeamMember).where(TeamMember.team_id == tid))
    for m in body.members:
        session.add(TeamMember(team_id=tid, user_id=m.user_id, weight=m.weight))
    await session.commit()
    return await _team_out(session, t)


# ---------- security ----------

@router.get("/security", tags=["security"])
async def get_security(request: Request, user=Depends(require("settings.manage")), session: AsyncSession = Depends(db)):
    s = await svc.get_security(session)
    await session.commit()
    return {"ip_allowlist": s.ip_allowlist, "notify_on": s.notify_on, "max_failed_logins": s.max_failed_logins,
            "events": svc.SECURITY_EVENT_TEXT, "my_ip": client_ip(request)}


@router.put("/security", tags=["security"])
async def put_security(body: SecurityIn, request: Request, user=Depends(require("settings.manage")),
                       session: AsyncSession = Depends(db)):
    bad = [c for c in body.ip_allowlist if not valid_cidr(c)]
    if bad:
        raise HTTPException(422, f"آی‌پی نامعتبر: {', '.join(bad)}")
    from app.core.security import ip_in
    if body.ip_allowlist and not ip_in(client_ip(request), body.ip_allowlist):
        raise HTTPException(409, "آی‌پی فعلی شما در فهرست نیست؛ با ذخیره این فهرست خودتان قفل می‌شوید")
    s = await svc.get_security(session)
    s.ip_allowlist, s.notify_on, s.max_failed_logins = body.ip_allowlist, body.notify_on, body.max_failed_logins
    await session.commit()
    return {"ok": True}


@router.post("/security/test-ip", tags=["security"])
async def test_ip(body: SecurityIn, request: Request, user=Depends(require("settings.manage"))):
    from app.core.security import ip_in
    ip = client_ip(request)
    return {"ip": ip, "allowed": (not body.ip_allowlist) or ip_in(ip, body.ip_allowlist)}


@router.get("/sessions", tags=["security"])
async def list_sessions(user=Depends(require("settings.manage")), session: AsyncSession = Depends(db)):
    rows = (await session.execute(
        select(UserSession, User.full_name).join(User, User.id == UserSession.user_id)
        .where(UserSession.revoked_at.is_(None), UserSession.expires_at > utcnow(), User.tenant_id == user.tenant_id)
        .order_by(UserSession.last_seen_at.desc()))).all()
    hidden = {o.id for o in await _hidden_owners(session, user)}
    rows = [(s, name) for s, name in rows if s.user_id not in hidden]
    return [{"id": s.id, "family_id": s.family_id, "user": name, "ip": s.ip, "user_agent": s.user_agent,
             "created_at": s.created_at, "last_seen_at": s.last_seen_at} for s, name in rows]


@router.post("/sessions/{family_id}/revoke", tags=["security"])
async def revoke_session(family_id: uuid.UUID, user=Depends(require("settings.manage")),
                         session: AsyncSession = Depends(db)):
    for owner in await _hidden_owners(session, user):
        if (await session.execute(select(UserSession.id).where(UserSession.family_id == family_id,
                                                               UserSession.user_id == owner.id))).first():
            raise HTTPException(403, "نشست مالک را فقط خود مالک می‌بندد")
    await svc.logout(session, family_id)
    return {"ok": True}


# ---------- audit log (read-only; no update/delete endpoints by design) ----------

@router.get("/audit", tags=["audit"])
async def audit_log(user=Depends(require("audit.view")), session: AsyncSession = Depends(db),
                    actor_id: uuid.UUID | None = None, actor_type: str | None = None, action: str | None = None,
                    entity_type: str | None = None, entity_id: uuid.UUID | None = None,
                    date_from: datetime | None = None, date_to: datetime | None = None,
                    limit: int = Query(50, le=200), before: datetime | None = None):
    stmt = select(AuditLog).where(AuditLog.tenant_id == user.tenant_id)
    for col, val in ((AuditLog.actor_id, actor_id), (AuditLog.actor_type, actor_type), (AuditLog.action, action),
                     (AuditLog.entity_type, entity_type), (AuditLog.entity_id, entity_id)):
        if val is not None:
            stmt = stmt.where(col == val)
    if date_from:
        stmt = stmt.where(AuditLog.created_at >= date_from)
    if date_to:
        stmt = stmt.where(AuditLog.created_at < date_to)
    if before:
        stmt = stmt.where(AuditLog.created_at < before)
    hidden = await _hidden_owners(session, user)
    ids = [o.id for o in hidden]
    if hidden:          # nothing about the owner's account: its changes, sign-ins, or sign-in attempts
        stmt = stmt.where(
            or_(AuditLog.entity_type.is_(None), AuditLog.entity_type != "users", AuditLog.entity_id.is_(None),
                AuditLog.entity_id.not_in(ids)),
            or_(AuditLog.actor_id.is_(None), AuditLog.actor_id.not_in(ids),
                AuditLog.action.not_in(["login", "logout", "login_failed"])),
            func.coalesce(AuditLog.meta["email"].astext, "").not_in([o.email for o in hidden]))
    rows = (await session.execute(stmt.order_by(AuditLog.created_at.desc()).limit(limit))).scalars().all()
    return [{"id": r.id, "created_at": r.created_at, "sentence": sentence(r), "actor_name": r.actor_name,
             "actor_type": r.actor_type, "source_badge": ACTOR_BADGES.get(r.actor_type, r.actor_type),
             "action": r.action, "entity_type": r.entity_type, "entity_id": r.entity_id,
             "changes": [{k: c[k] for k in ("label", "old_display", "new_display")} for c in r.changes or []],
             "ip": None if r.actor_id in ids else r.ip, "meta": r.meta} for r in rows]
