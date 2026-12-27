"""Module 1 data model (SPEC 1.1)."""
from datetime import datetime
import uuid

from sqlalchemy import (
    BigInteger, Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, func, text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.base import Base, IdMixin, TenantMixin, TimestampMixin, new_id, utcnow

VISIBILITY_LEVELS = ("owner_only", "owner_and_group", "owner_and_team", "everyone")
VISIBILITY_LABELS = {
    "owner_only": "فقط مسئول",
    "owner_and_group": "مسئول و هم‌گروهی‌ها",
    "owner_and_team": "مسئول و هم‌تیمی‌ها",
    "everyone": "همه",
}
VISIBILITY_ENTITIES = ("deal", "case", "person", "company")


class Tenant(IdMixin, Base):
    __tablename__ = "tenants"
    name: Mapped[str] = mapped_column(String(200))


class Role(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "roles"
    __audited__ = True
    __label__ = "نقش"
    key: Mapped[str | None] = mapped_column(String(50))          # owner | manager | user for system roles
    name: Mapped[str] = mapped_column(String(100), info={"label": "نام"})
    is_system: Mapped[bool] = mapped_column(Boolean, default=False)
    permissions: Mapped[list[str]] = mapped_column(ARRAY(String), default=list, info={"label": "دسترسی‌ها", "permissions": True})

    @property
    def is_owner(self) -> bool:
        return self.key == "owner"


class VisibilityGroup(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "visibility_groups"
    __audited__ = True
    __label__ = "گروه مجوز مشاهده"
    name: Mapped[str] = mapped_column(String(100), info={"label": "نام"})
    rules: Mapped[dict] = mapped_column(JSONB, default=lambda: {e: "owner_only" for e in VISIBILITY_ENTITIES},
                                        info={"label": "قواعد"})


class User(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "users"
    __audited__ = True
    __display__ = "full_name"
    __label__ = "کاربر"
    # Unique per tenant, not globally: the company switcher lets the same email have a separate account
    # (own role, own permissions) in more than one tenant, linked only by that shared, verified address.
    email: Mapped[str] = mapped_column(String(255), info={"label": "ایمیل"})
    __table_args__ = (UniqueConstraint("tenant_id", "email", name="uq_users_tenant_email"),)
    mobile: Mapped[str | None] = mapped_column(String(20), info={"label": "موبایل"})
    full_name: Mapped[str] = mapped_column(String(200), info={"label": "نام"})
    avatar: Mapped[str | None] = mapped_column(String(500))
    password_hash: Mapped[str] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, info={"label": "فعال", "bool": ("غیرفعال", "فعال")})
    role_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("roles.id"), info={"label": "نقش"})
    # «deleted» hides a colleague who left; the row stays, so their name stays on everything they did
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), info={"label": "حذف‌شده در"})
    visibility_group_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("visibility_groups.id"),
                                                                  info={"label": "گروه مجوز مشاهده"})
    code: Mapped[int | None] = mapped_column(BigInteger, info={"label": "کد پرسنلی"})
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    telegram_chat_id: Mapped[str | None] = mapped_column(String(50))
    bale_chat_id: Mapped[str | None] = mapped_column(String(50))
    settings: Mapped[dict] = mapped_column(JSONB, default=dict)

    role: Mapped[Role] = relationship(lazy="joined")
    visibility_group: Mapped[VisibilityGroup | None] = relationship(lazy="joined")


class Team(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "teams"
    __audited__ = True
    __label__ = "تیم"
    name: Mapped[str] = mapped_column(String(100), info={"label": "نام"})
    manager_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), info={"label": "مدیر تیم"})
    description: Mapped[str | None] = mapped_column(Text, info={"label": "توضیحات"})


class TeamMember(Base):
    __tablename__ = "team_members"
    team_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("teams.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    weight: Mapped[int] = mapped_column(Integer, default=1)


class UserSession(IdMixin, Base):
    __tablename__ = "sessions"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    family_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), index=True, default=new_id)
    refresh_token_hash: Mapped[str] = mapped_column(String(128), unique=True)
    ip: Mapped[str | None] = mapped_column(String(64))
    user_agent: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AuditLog(Base):
    """Partitioned monthly by created_at (partitions created by migration + cron)."""
    __tablename__ = "audit_logs"
    __table_args__ = {"postgresql_partition_by": "RANGE (created_at)"}
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=new_id)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True, default=utcnow)
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), index=True)
    actor_type: Mapped[str] = mapped_column(String(20))
    actor_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    actor_name: Mapped[str | None] = mapped_column(String(200))
    action: Mapped[str] = mapped_column(String(40), index=True)
    entity_type: Mapped[str | None] = mapped_column(String(50), index=True)
    entity_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    entity_label: Mapped[str | None] = mapped_column(String(300))
    changes: Mapped[list] = mapped_column(JSONB, default=list)
    meta: Mapped[dict] = mapped_column(JSONB, default=dict)
    ip: Mapped[str | None] = mapped_column(String(64))
    user_agent: Mapped[str | None] = mapped_column(String(500))


class SecuritySettings(TenantMixin, Base):
    __tablename__ = "security_settings"
    __audited__ = True
    __label__ = "تنظیمات امنیتی"
    __mapper_args__ = {"primary_key": ["tenant_id"]}
    ip_allowlist: Mapped[list[str]] = mapped_column(ARRAY(String), default=list, info={"label": "آی‌پی‌های مجاز"})
    notify_on: Mapped[list[str]] = mapped_column(
        ARRAY(String),
        default=lambda: ["pipeline.deleted", "stage.deleted", "export.created", "login.locked", "role.changed"],
        info={"label": "اعلان‌های امنیتی"},
    )
    max_failed_logins: Mapped[int] = mapped_column(Integer, default=3, info={"label": "حداکثر ورود ناموفق"})


class LoginFailure(IdMixin, Base):
    """Failed-login counter (DB-backed so it survives restarts; window computed at query time)."""
    __tablename__ = "login_failures"
    email: Mapped[str] = mapped_column(String(255), index=True)
    ip: Mapped[str | None] = mapped_column(String(64))
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class LoginLock(Base):
    __tablename__ = "login_locks"
    email: Mapped[str] = mapped_column(String(255), primary_key=True)
    until: Mapped[datetime] = mapped_column(DateTime(timezone=True))
