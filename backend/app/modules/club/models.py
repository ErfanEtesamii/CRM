"""Module 8 tables (SPEC 8.2). Ledgers are append-only (only `status`/`remaining` change on earn rows); cached balances are rebuilt from them."""
from datetime import date, datetime
import uuid

from sqlalchemy import BigInteger, Boolean, Date, DateTime, ForeignKey, Index, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.base import Base, IdMixin, TenantMixin, TimestampMixin, utcnow

CHANNELS = {"website": "وب‌سایت", "in_person": "حضوری", "digikala": "دیجی‌کالا", "snappshop": "اسنپ‌شاپ", "basalam": "باسلام",
            "tapsishop": "تپسی‌شاپ", "b2b": "سازمانی"}
LEDGER_TYPES = {"earn": "خرید", "bonus": "پاداش", "redeem": "استفاده", "expire": "انقضا", "reverse": "برگشت", "adjust": "اصلاح",
                "transfer_in": "انتقال ورودی", "transfer_out": "انتقال خروجی"}
RULE_TRIGGERS = ("purchase", "join", "profile_complete", "birthday", "review", "referral_referrer", "referral_referee", "first_purchase", "custom_event")
COUPON_KINDS = {"percent": "درصدی", "amount": "مبلغی", "free_shipping": "ارسال رایگان", "gift_product": "هدیه"}


SEGMENTS = {"b2b": "سازمانی", "online": "اینترنتی", "in_person": "حضوری"}


class ClubProgram(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "club_programs"
    __audited__ = True
    __label__ = "برنامه باشگاه"
    name: Mapped[str] = mapped_column(String(120), default="باشگاه مشتریان فرازهنر")
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    earn_rate: Mapped[int] = mapped_column(BigInteger, default=10_000)               # rials per point
    rounding: Mapped[str] = mapped_column(String(10), default="floor")
    pending_days: Mapped[int] = mapped_column(Integer, default=14)
    expiry_months: Mapped[int] = mapped_column(Integer, default=12)
    point_value_rials: Mapped[int] = mapped_column(BigInteger, default=1_000)         # 1 point = 100 Toman
    min_redeem_points: Mapped[int] = mapped_column(Integer, default=500)
    max_redeem_percent: Mapped[int] = mapped_column(Integer, default=30)
    channels_enabled: Mapped[list] = mapped_column(JSONB, default=lambda: ["website", "in_person", "digikala", "snappshop", "basalam", "tapsishop"])
    settings: Mapped[dict | None] = mapped_column(JSONB)     # b2b_cap_rials, thank_you_percent/days, referral_monthly_limit, approval_threshold, terms


class ClubTier(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "club_tiers"
    __audited__ = True
    __label__ = "سطح باشگاه"
    program_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("club_programs.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(60))
    order: Mapped[int] = mapped_column(Integer, default=0)
    min_spend_rials: Mapped[int] = mapped_column(BigInteger, default=0)
    multiplier: Mapped[float] = mapped_column(Numeric(5, 2), default=1)
    segment: Mapped[str | None] = mapped_column(String(10))           # "b2b"; None = internet and in-person members
    min_orders: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    benefits: Mapped[dict | None] = mapped_column(JSONB)
    color: Mapped[str | None] = mapped_column(String(20))
    icon: Mapped[str | None] = mapped_column(String(30))


class ClubMember(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "club_members"
    __audited__ = True
    __label__ = "عضو باشگاه"
    __table_args__ = (UniqueConstraint("tenant_id", "person_id", name="uq_club_members_person"), UniqueConstraint("tenant_id", "member_no", name="uq_club_members_no"),
                      UniqueConstraint("tenant_id", "referral_code", name="uq_club_members_refcode"))
    person_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("people.id", ondelete="CASCADE"))
    member_no: Mapped[str] = mapped_column(String(20))
    program_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("club_programs.id"))
    tier_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("club_tiers.id"))
    status: Mapped[str] = mapped_column(String(12), default="active")
    joined_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    joined_via: Mapped[str] = mapped_column(String(10), default="auto")
    referral_code: Mapped[str] = mapped_column(String(12))
    referred_by_member_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    spend_12m: Mapped[int] = mapped_column(BigInteger, default=0)
    orders_12m: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    segment: Mapped[str] = mapped_column(String(10), default="online", server_default="online", index=True)
    segment_manual: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    points_available: Mapped[int] = mapped_column(Integer, default=0)
    points_pending: Mapped[int] = mapped_column(Integer, default=0)
    wallet_balance: Mapped[int] = mapped_column(BigInteger, default=0)
    tier_locked_until: Mapped[date | None] = mapped_column(Date)
    marketing_opt_in: Mapped[bool] = mapped_column(Boolean, default=True)
    last_activity_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PointsLedger(IdMixin, TenantMixin, Base):
    __tablename__ = "club_points_ledger"
    __table_args__ = (UniqueConstraint("member_id", "source_type", "source_id", "type", name="uq_points_idem"),
                      Index("ix_points_member_status", "member_id", "status"))
    member_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("club_members.id", ondelete="CASCADE"), index=True)
    type: Mapped[str] = mapped_column(String(14))
    points: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(10), default="pending")
    available_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    remaining: Mapped[int] = mapped_column(Integer, default=0)
    source_type: Mapped[str] = mapped_column(String(12))
    source_id: Mapped[str] = mapped_column(String(80))
    rule_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    note: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    expiry_warned: Mapped[int] = mapped_column(Integer, default=0)       # 30 / 7 day reminders already sent


class WalletLedger(IdMixin, TenantMixin, Base):
    __tablename__ = "club_wallet_ledger"
    member_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("club_members.id", ondelete="CASCADE"), index=True)
    amount_rials: Mapped[int] = mapped_column(BigInteger)
    type: Mapped[str] = mapped_column(String(20))
    ref: Mapped[str | None] = mapped_column(String(80))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class EarnRule(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "club_earn_rules"
    __audited__ = True
    __label__ = "قانون امتیاز"
    program_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("club_programs.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(120))
    trigger: Mapped[str] = mapped_column(String(24))
    conditions: Mapped[dict | None] = mapped_column(JSONB)     # {"channels": [...], "product_group_ids": [...], "min_amount": n, "tiers": [...], "from": iso, "to": iso}
    points_fixed: Mapped[int | None] = mapped_column(Integer)
    multiplier: Mapped[float | None] = mapped_column(Numeric(5, 2))
    max_per_member: Mapped[int | None] = mapped_column(Integer)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    priority: Mapped[int] = mapped_column(Integer, default=0)


class Coupon(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "coupons"
    __audited__ = True
    __label__ = "کد تخفیف"
    __table_args__ = (UniqueConstraint("tenant_id", "code"),)
    code: Mapped[str] = mapped_column(String(20))
    kind: Mapped[str] = mapped_column(String(14), default="percent")
    value: Mapped[int] = mapped_column(BigInteger, default=0)
    min_order_rials: Mapped[int] = mapped_column(BigInteger, default=0)
    max_discount_rials: Mapped[int | None] = mapped_column(BigInteger)
    member_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("club_members.id", ondelete="SET NULL"), index=True)
    campaign_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    channels: Mapped[list | None] = mapped_column(JSONB)
    product_group_ids: Mapped[list | None] = mapped_column(JSONB)
    starts_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    usage_limit: Mapped[int] = mapped_column(Integer, default=1)
    used_count: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(10), default="active")      # active | used | expired | cancelled
    woo_coupon_id: Mapped[str | None] = mapped_column(String(40))
    created_from: Mapped[str] = mapped_column(String(20), default="staff")


class CouponRedemption(IdMixin, TenantMixin, Base):
    __tablename__ = "coupon_redemptions"
    coupon_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("coupons.id", ondelete="CASCADE"), index=True)
    member_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    deal_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    order_ref: Mapped[str | None] = mapped_column(String(180))
    channel: Mapped[str | None] = mapped_column(String(20))
    discount_rials: Mapped[int] = mapped_column(BigInteger, default=0)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ClubCampaign(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "club_campaigns"
    __audited__ = True
    __label__ = "کمپین باشگاه"
    name: Mapped[str] = mapped_column(String(160))
    audience: Mapped[dict | None] = mapped_column(JSONB)                # people filter + {"club": {...}}
    reward: Mapped[dict | None] = mapped_column(JSONB)                  # {"points": n} | {"coupon": {"percent":10,"valid_days":14}} | {"wallet_rials": n}
    message: Mapped[str | None] = mapped_column(Text)
    template_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    channel: Mapped[str] = mapped_column(String(10), default="sms")
    schedule: Mapped[dict | None] = mapped_column(JSONB)                # {"mode": "once"|"recurring", "at": iso, "every_days": n}
    status: Mapped[str] = mapped_column(String(10), default="draft")   # draft | active | done | paused
    stats: Mapped[dict | None] = mapped_column(JSONB)
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Referral(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "referrals"
    referrer_member_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("club_members.id", ondelete="CASCADE"), index=True)
    referee_person_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), index=True)
    code_used: Mapped[str] = mapped_column(String(12))
    status: Mapped[str] = mapped_column(String(10), default="pending")      # pending | qualified | rewarded | rejected
    reason: Mapped[str | None] = mapped_column(Text)
    qualified_deal_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    reward_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ClubOtp(IdMixin, TenantMixin, Base):
    """Portal login and staff-assisted redemption codes (hashed, 5 minutes, 5 attempts)."""
    __tablename__ = "club_otps"
    mobile: Mapped[str] = mapped_column(String(20), index=True)
    purpose: Mapped[str] = mapped_column(String(12))            # login | redeem
    code_hash: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    used: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
