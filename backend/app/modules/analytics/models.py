"""Module 11 tables (SPEC 11.1): fact tables (reports read only these), goals, saved report favourites, dashboard layouts, RFM moves."""
from datetime import date, datetime
import uuid

from sqlalchemy import BigInteger, Boolean, Date, DateTime, Float, ForeignKey, Index, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.base import Base, IdMixin, TenantMixin, TimestampMixin, utcnow


class FactDeal(IdMixin, TenantMixin, Base):
    __tablename__ = "fact_deals"
    __table_args__ = (UniqueConstraint("tenant_id", "item_id", name="uq_fact_deals_item"), Index("ix_fact_deals_created", "tenant_id", "created_at"))
    item_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    number: Mapped[int] = mapped_column(BigInteger, default=0)
    title: Mapped[str] = mapped_column(String(300), default="")
    status: Mapped[str] = mapped_column(String(10), default="open")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    won_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    lost_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    pipeline_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), index=True)
    stage_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    owner_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    related_user_ids: Mapped[list[uuid.UUID]] = mapped_column(ARRAY(UUID(as_uuid=True)), default=list)
    team_ids: Mapped[list[uuid.UUID]] = mapped_column(ARRAY(UUID(as_uuid=True)), default=list)
    person_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    source_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    channel: Mapped[str] = mapped_column(String(40), default="website")
    person_group_ids: Mapped[list[uuid.UUID]] = mapped_column(ARRAY(UUID(as_uuid=True)), default=list)
    tag_ids: Mapped[list[uuid.UUID]] = mapped_column(ARRAY(UUID(as_uuid=True)), default=list)
    product_group_ids: Mapped[list[uuid.UUID]] = mapped_column(ARRAY(UUID(as_uuid=True)), default=list)
    amount: Mapped[int] = mapped_column(BigInteger, default=0)              # rials (converted with the stored rate)
    net_amount: Mapped[int] = mapped_column(BigInteger, default=0)          # after marketplace commission
    cycle_days: Mapped[float | None] = mapped_column(Float)
    lost_reason_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    health: Mapped[str | None] = mapped_column(String(10))                  # green | yellow | red
    refreshed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class FactCase(IdMixin, TenantMixin, Base):
    __tablename__ = "fact_cases"
    __table_args__ = (UniqueConstraint("tenant_id", "item_id", name="uq_fact_cases_item"),)
    item_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    number: Mapped[int] = mapped_column(BigInteger, default=0)
    title: Mapped[str] = mapped_column(String(300), default="")
    status: Mapped[str] = mapped_column(String(10), default="open")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    pipeline_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), index=True)
    stage_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    owner_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    related_user_ids: Mapped[list[uuid.UUID]] = mapped_column(ARRAY(UUID(as_uuid=True)), default=list)
    team_ids: Mapped[list[uuid.UUID]] = mapped_column(ARRAY(UUID(as_uuid=True)), default=list)
    source_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    tag_ids: Mapped[list[uuid.UUID]] = mapped_column(ARRAY(UUID(as_uuid=True)), default=list)
    close_days: Mapped[float | None] = mapped_column(Float)


class FactStageMove(IdMixin, TenantMixin, Base):
    __tablename__ = "fact_stage_moves"
    __table_args__ = (Index("ix_fact_moves_item", "tenant_id", "item_id"), Index("ix_fact_moves_at", "tenant_id", "moved_at"))
    item_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    history_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), unique=True)
    pipeline_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    from_stage_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    to_stage_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    moved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    days_in_from: Mapped[float | None] = mapped_column(Float)               # time spent in the stage being left
    owner_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    kind: Mapped[str] = mapped_column(String(10), default="deal")


class FactActivity(IdMixin, TenantMixin, Base):
    __tablename__ = "fact_activities"
    __table_args__ = (UniqueConstraint("tenant_id", "activity_id", name="uq_fact_activities_activity"),)
    activity_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    type_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), index=True)
    owner_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), index=True)
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    done: Mapped[bool] = mapped_column(Boolean, default=False)
    done_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    on_time: Mapped[bool | None] = mapped_column(Boolean)
    item_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))


class FactClub(IdMixin, TenantMixin, Base):
    __tablename__ = "fact_club"
    __table_args__ = (UniqueConstraint("tenant_id", "day", name="uq_fact_club_day"),)
    day: Mapped[date] = mapped_column(Date)
    points_issued: Mapped[int] = mapped_column(BigInteger, default=0)
    points_redeemed: Mapped[int] = mapped_column(BigInteger, default=0)
    points_expired: Mapped[int] = mapped_column(BigInteger, default=0)
    new_members: Mapped[int] = mapped_column(Integer, default=0)
    members_by_tier: Mapped[dict | None] = mapped_column(JSONB)


class Goal(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "goals"
    __audited__ = True
    __label__ = "هدف"
    name: Mapped[str] = mapped_column(String(160))
    kind: Mapped[str] = mapped_column(String(20))              # deals_added | deals_advanced | deals_won | activities_done
    unit: Mapped[str] = mapped_column(String(8), default="count")      # count | amount
    pipeline_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    stage_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))              # deals_advanced
    activity_type_ids: Mapped[list[uuid.UUID]] = mapped_column(ARRAY(UUID(as_uuid=True)), default=list)
    scope: Mapped[str] = mapped_column(String(10), default="all")     # all | user | team
    scope_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    period: Mapped[str] = mapped_column(String(10), default="monthly")   # monthly | seasonal | yearly
    recurring: Mapped[bool] = mapped_column(Boolean, default=True)
    start_date: Mapped[date] = mapped_column(Date)
    target: Mapped[int] = mapped_column(BigInteger, default=0)
    user_targets: Mapped[dict | None] = mapped_column(JSONB)        # {user_id: target} optional split
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    alerted_period: Mapped[str | None] = mapped_column(String(20))     # period start already alerted


class ReportFavorite(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "report_favorites"
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), index=True)
    name: Mapped[str] = mapped_column(String(160))
    report: Mapped[str] = mapped_column(String(40))
    filters: Mapped[dict] = mapped_column(JSONB, default=dict)


class DashboardLayout(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "dashboard_layouts"
    user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)     # None = published default
    layout: Mapped[dict] = mapped_column(JSONB, default=dict)        # {"order": [...], "hidden": [...]}


class RfmMove(IdMixin, TenantMixin, Base):
    __tablename__ = "rfm_moves"
    person_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), index=True)
    from_segment: Mapped[str | None] = mapped_column(String(30))
    to_segment: Mapped[str] = mapped_column(String(30))
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
