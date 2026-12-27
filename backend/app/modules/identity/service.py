"""Module 1 services: auth, login guard, sessions, roles, deactivation wizard."""
from dataclasses import dataclass
from datetime import timedelta
import uuid

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import write_audit
from app.core.base import utcnow
from app.core.config import get_settings
from app.core.context import Actor, current_tenant_id
from app.core.events import emit, subscribe
from app.core.security import (create_access_token, hash_password, hash_token, ip_in, new_refresh_token,
                               verify_password)
from app.modules.identity.models import (LoginFailure, LoginLock, Role, SecuritySettings, User, UserSession)
from app.modules.identity.permissions import PERMISSIONS, ROLE_SEEDS

FAILED_WINDOW = timedelta(minutes=15)
LOCK_FOR = timedelta(minutes=15)


class AuthError(Exception):
    status = 401
    def __init__(self, message: str, code: str = "invalid_credentials"):
        super().__init__(message)
        self.code = code


class Forbidden(AuthError):
    status = 403


class Conflict(Exception):
    pass


@dataclass
class Tokens:
    access_token: str
    refresh_token: str
    session_id: uuid.UUID


async def get_security(session: AsyncSession) -> SecuritySettings:
    s = await session.get(SecuritySettings, current_tenant_id())
    if s is None:
        s = SecuritySettings(tenant_id=current_tenant_id(), ip_allowlist=[], max_failed_logins=3)
        s.notify_on = ["pipeline.deleted", "stage.deleted", "export.created", "login.locked", "role.changed"]
        session.add(s)
        await session.flush()
    return s


async def find_active_user(session: AsyncSession, email: str) -> User | None:
    return (await session.execute(
        select(User).where(func.lower(User.email) == email.strip().lower(), User.is_active.is_(True),
                           User.tenant_id == current_tenant_id()))).scalar_one_or_none()


async def sibling_companies(session: AsyncSession, email: str) -> list[dict]:
    """Every tenant the same person (matched by email) has an active account in — for the company switcher
    («تغییر شرکت»). A real membership table would be heavier than this product needs: one user per tenant,
    linked only by a shared, verified email, mirrors how the rest of the app already treats tenants as fully
    separate (own roles, own data) while still letting one person hop between the companies they work at."""
    from app.modules.identity.models import Tenant
    rows = (await session.execute(
        select(User.id, User.tenant_id, Tenant.name).join(Tenant, Tenant.id == User.tenant_id)
        .where(func.lower(User.email) == email.strip().lower(), User.is_active.is_(True))
        .order_by(Tenant.name))).all()
    return [{"user_id": uid, "tenant_id": tid, "tenant_name": name} for uid, tid, name in rows]


async def switch_company(session: AsyncSession, email: str, tenant_id: uuid.UUID, ip, ua) -> Tokens:
    user = (await session.execute(select(User).where(
        func.lower(User.email) == email.strip().lower(), User.tenant_id == tenant_id,
        User.is_active.is_(True)))).scalar_one_or_none()
    if user is None:
        raise Forbidden("حساب شما در این شرکت پیدا نشد", "not_found")
    return await _create_session(session, user, ip, ua)


async def _create_session(session: AsyncSession, user: User, ip, ua, family_id=None) -> Tokens:
    refresh = new_refresh_token()
    us = UserSession(user_id=user.id, refresh_token_hash=hash_token(refresh), ip=ip, user_agent=ua,
                     expires_at=utcnow() + timedelta(days=get_settings().refresh_token_days))
    if family_id:
        us.family_id = family_id
    session.add(us)
    await session.flush()
    return Tokens(create_access_token(user.id, us.family_id, user.tenant_id), refresh, us.family_id)


async def login(session: AsyncSession, email: str, password: str, ip: str | None, ua: str | None = None) -> Tokens:
    """SPEC 1.3 step 3 (login guard)."""
    email_n = email.strip().lower()
    sec = await get_security(session)
    actor = Actor(type="user", name=email_n, ip=ip, user_agent=ua)
    if sec.ip_allowlist and not ip_in(ip, sec.ip_allowlist):
        write_audit(session, "login_failed", meta={"reason": "ip_blocked", "email": email_n}, actor=actor)
        await session.commit()
        raise Forbidden("ورود از این آی‌پی مجاز نیست", "ip_blocked")

    lock = await session.get(LoginLock, email_n)
    if lock and lock.until > utcnow():
        write_audit(session, "login_failed", meta={"reason": "locked", "email": email_n}, actor=actor)
        await session.commit()
        raise AuthError("به دلیل چند ورود ناموفق، حساب برای ۱۵ دقیقه قفل شده است", "locked")

    user = await find_active_user(session, email_n)
    if not user or not verify_password(password, user.password_hash):
        session.add(LoginFailure(email=email_n, ip=ip))
        await session.flush()
        n = (await session.execute(select(func.count()).select_from(LoginFailure).where(
            LoginFailure.email == email_n, LoginFailure.at > utcnow() - FAILED_WINDOW))).scalar_one()
        write_audit(session, "login_failed", meta={"reason": "bad_password", "email": email_n, "count": n},
                    actor=actor)
        if n >= sec.max_failed_logins:
            await session.merge(LoginLock(email=email_n, until=utcnow() + LOCK_FOR))
            emit(session, "login.locked", "users", user.id if user else None,
                 {"email": email_n, "ip": ip, "failed": n})
        await session.commit()
        raise AuthError("ایمیل یا رمز عبور نادرست است")

    await session.execute(delete(LoginFailure).where(LoginFailure.email == email_n))
    await session.execute(delete(LoginLock).where(LoginLock.email == email_n))
    tokens = await _create_session(session, user, ip, ua)
    session.info["skip_audit"] = True        # last_login_at is not a business change
    user.last_login_at = utcnow()
    await session.flush()
    session.info["skip_audit"] = False
    write_audit(session, "login", entity_type="users", entity_id=user.id, entity_label_=user.full_name,
                actor=Actor(type="user", id=user.id, name=user.full_name, ip=ip, user_agent=ua))
    await session.commit()
    return tokens


async def refresh(session: AsyncSession, refresh_token: str, ip=None, ua=None) -> Tokens:
    """Rotate the refresh token. Reusing a revoked token revokes the whole session family."""
    us = (await session.execute(select(UserSession).where(
        UserSession.refresh_token_hash == hash_token(refresh_token)))).scalar_one_or_none()
    if us is None:
        raise AuthError("نشست نامعتبر است", "invalid_session")
    if us.revoked_at is not None:
        await session.execute(update(UserSession).where(UserSession.family_id == us.family_id,
                                                        UserSession.revoked_at.is_(None)).values(revoked_at=utcnow()))
        write_audit(session, "login_failed", entity_type="users", entity_id=us.user_id,
                    meta={"reason": "refresh_reuse"})
        await session.commit()
        raise AuthError("نشست به دلیل استفاده دوباره از توکن باطل شد", "token_reuse")
    if us.expires_at < utcnow():
        raise AuthError("نشست منقضی شده است", "expired")
    user = await session.get(User, us.user_id)
    if not user or not user.is_active:
        raise AuthError("حساب غیرفعال است", "inactive")
    us.revoked_at = utcnow()
    tokens = await _create_session(session, user, ip or us.ip, ua or us.user_agent, family_id=us.family_id)
    await session.commit()
    return tokens


async def logout(session: AsyncSession, family_id: uuid.UUID):
    await session.execute(update(UserSession).where(UserSession.family_id == family_id,
                                                    UserSession.revoked_at.is_(None)).values(revoked_at=utcnow()))
    await session.commit()


async def is_session_active(session: AsyncSession, family_id: uuid.UUID) -> bool:
    n = (await session.execute(select(func.count()).select_from(UserSession).where(
        UserSession.family_id == family_id, UserSession.revoked_at.is_(None)))).scalar_one()
    return n > 0


async def revoke_user_sessions(session: AsyncSession, user_id: uuid.UUID):
    await session.execute(update(UserSession).where(UserSession.user_id == user_id,
                                                    UserSession.revoked_at.is_(None)).values(revoked_at=utcnow()))


# ---------------- roles ----------------

async def seed_roles(session: AsyncSession) -> dict[str, Role]:
    out = {}
    for key, (name, perms) in ROLE_SEEDS.items():
        r = (await session.execute(select(Role).where(Role.key == key, Role.tenant_id == current_tenant_id()))
             ).scalar_one_or_none()
        if r is None:
            r = Role(key=key, name=name, is_system=True, permissions=list(perms))
            session.add(r)
        out[key] = r
    await session.flush()
    return out


async def owners(session: AsyncSession) -> list[User]:
    return (await session.execute(select(User).join(Role, User.role_id == Role.id).where(
        Role.key == "owner", User.is_active.is_(True), User.tenant_id == current_tenant_id()))).scalars().all()


async def ensure_not_last_owner(session: AsyncSession, user: User, new_role: Role | None = None, deactivating=False):
    if not user.role.is_owner:
        return
    if not deactivating and (new_role is None or new_role.is_owner):
        return
    if len([o for o in await owners(session) if o.id != user.id]) == 0:
        raise Conflict("آخرین مالک سیستم را نمی‌توان غیرفعال یا تنزل داد")


async def set_role(session: AsyncSession, user: User, role: Role):
    await ensure_not_last_owner(session, user, new_role=role)
    old = user.role.name
    user.role_id = role.id
    user.role = role
    emit(session, "role.changed", "users", user.id, {"user": user.full_name, "from": old, "to": role.name})


def validate_permissions(perms: list[str]) -> list[str]:
    bad = [p for p in perms if p not in PERMISSIONS]
    if bad:
        raise Conflict(f"دسترسی ناشناخته: {', '.join(bad)}")
    return sorted(set(perms))


async def create_user(session: AsyncSession, email: str, full_name: str, password: str, role: Role,
                      mobile: str | None = None, visibility_group_id=None) -> User:
    from app.shared.sequences import next_number
    exists = (await session.execute(select(User.deleted_at).where(func.lower(User.email) == email.lower(),
                                                                  User.tenant_id == current_tenant_id()))).first()
    if exists and exists.deleted_at:
        raise Conflict("این ایمیل متعلق به یک کاربر حذف‌شده است؛ او را از «حذف‌شده‌ها» بازگردانید")
    if exists:
        raise Conflict("این ایمیل قبلاً ثبت شده است")
    u = User(email=email.lower(), full_name=full_name, password_hash=hash_password(password), role_id=role.id,
             mobile=mobile, visibility_group_id=visibility_group_id, code=await next_number(session, "user"),
             settings={})
    session.add(u)
    await session.flush()
    await session.refresh(u, ["role", "visibility_group"])
    return u


# ---------------- deactivation wizard (SPEC 1.3 step 8) ----------------

@dataclass
class Owned:
    """Later modules register every owner-bearing entity here (deals, cases, people,
    companies, planned activities...) so the wizard can count and transfer them."""
    key: str
    label: str
    model: object
    owner_field: str = "owner_id"
    open_clause: object = None      # callable(Model) -> SQL condition, e.g. status == 'open'


OWNED: dict[str, Owned] = {}


def register_owned(o: Owned):
    OWNED[o.key] = o


def _owned_where(o: Owned, user_id):
    m = o.model
    conds = [getattr(m, o.owner_field) == user_id]
    if hasattr(m, "tenant_id"):
        conds.append(m.tenant_id == current_tenant_id())
    if hasattr(m, "deleted_at"):
        conds.append(m.deleted_at.is_(None))
    if o.open_clause is not None:
        conds.append(o.open_clause(m))
    return conds


async def deactivation_preview(session: AsyncSession, user: User) -> dict[str, dict]:
    out = {}
    for o in OWNED.values():
        n = (await session.execute(select(func.count()).select_from(o.model).where(*_owned_where(o, user.id)))
             ).scalar_one()
        out[o.key] = {"label": o.label, "count": n}
    return out


async def deactivate(session: AsyncSession, user: User, default_target_id: uuid.UUID | None,
                     per_entity: dict[str, uuid.UUID] | None = None) -> dict[str, int]:
    """One transaction: reassign every open item, audit counts, deactivate, revoke sessions."""
    per_entity = per_entity or {}
    await ensure_not_last_owner(session, user, deactivating=True)
    preview = await deactivation_preview(session, user)
    moved = {}
    for key, info in preview.items():
        if info["count"] == 0:
            continue
        target_id = per_entity.get(key) or default_target_id
        if target_id is None:
            raise Conflict(f"برای «{info['label']}» کاربر مقصد انتخاب نشده است")
        target = await session.get(User, target_id)
        if target is None or not target.is_active or target.id == user.id:
            raise Conflict("کاربر مقصد معتبر نیست")
        o = OWNED[key]
        res = await session.execute(update(o.model).where(*_owned_where(o, user.id))
                                    .values({o.owner_field: target_id}).execution_options(synchronize_session=False))
        moved[key] = res.rowcount
        write_audit(session, "update", entity_type=key, entity_label_=info["label"],
                    changes=[{"field": o.owner_field, "label": "مسئول", "old": str(user.id), "new": str(target_id),
                              "old_display": user.full_name, "new_display": target.full_name}],
                    meta={"bulk": True, "count": res.rowcount, "reason": "deactivation"})
    user.is_active = False
    await revoke_user_sessions(session, user.id)
    emit(session, "user.deactivated", "users", user.id, {"moved": moved})
    return moved


# ---------------- security notifications (SPEC 1.3 step 7) ----------------

SECURITY_EVENT_TEXT = {
    "pipeline.deleted": "یک کاریز حذف شد",
    "stage.deleted": "یک مرحله کاریز حذف شد",
    "export.created": "از اطلاعات خروجی گرفته شد",
    "login.locked": "سه بار ورود ناموفق؛ حساب قفل شد",
    "role.changed": "نقش یک کاربر تغییر کرد",
}


@subscribe(*SECURITY_EVENT_TEXT.keys())
async def _security_notify(session: AsyncSession, evt):
    from app.shared.notifications import notify
    sec = await get_security(session)
    if evt.type not in (sec.notify_on or []):
        return
    p = evt.payload or {}
    detail = "، ".join(f"{k}: {v}" for k, v in p.items() if k in ("email", "ip", "user", "from", "to", "name"))
    for o in await owners(session):
        await notify(session, o, "security", SECURITY_EVENT_TEXT[evt.type], detail or None,
                     link="/settings/audit", important=True)
