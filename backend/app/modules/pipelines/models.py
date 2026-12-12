"""Module 4 tables (SPEC 4.1): pipelines and stages, the shared pipeline_items core for
deals and cases, involved people, links, deal lines, stage history, lost reasons,
sources, tags and pins."""
from datetime import date, datetime
import uuid

from sqlalchemy import (BigInteger, Boolean, Date, DateTime, ForeignKey, Index, Integer, Numeric, String, Text,
                        UniqueConstraint)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.base import Base, IdMixin, SoftDeleteMixin, TenantMixin, TimestampMixin, utcnow

KINDS = {"deal": "معامله", "case": "کارت"}
STATUSES = {"open": "جاری", "won": "موفق", "lost": "ناموفق", "closed": "بسته"}
PAYMENT_STATUSES = {"unpaid": "پرداخت نشده", "partial": "پرداخت ناقص", "paid": "پرداخت شده"}
PRIORITIES = {"low": "کم", "normal": "معمولی", "high": "زیاد"}


class Pipeline(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "pipelines"
    __audited__ = True
    __label__ = "کاریز"
    kind: Mapped[str] = mapped_column(String(10), info={"label": "نوع", "labels": KINDS})
    name: Mapped[str] = mapped_column(String(150), info={"label": "نام"})
    order: Mapped[int] = mapped_column(Integer, default=0, info={"label": "ترتیب"})
    use_probability: Mapped[bool] = mapped_column(Boolean, default=True, info={"label": "احتمال موفقیت معامله"})
    global_rotten_days: Mapped[int | None] = mapped_column(Integer, info={"label": "شاخص فاسد کلی"})
    default_owner_rule: Mapped[str | None] = mapped_column(String(50), info={"label": "قانون مسئول پیش‌فرض"})
    archived: Mapped[bool] = mapped_column(Boolean, default=False, info={"label": "بایگانی"})


class Stage(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "stages"
    __audited__ = True
    __label__ = "مرحله"
    pipeline_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("pipelines.id", ondelete="CASCADE"), index=True,
                                                   info={"label": "کاریز"})
    name: Mapped[str] = mapped_column(String(150), info={"label": "نام"})
    emoji: Mapped[str | None] = mapped_column(String(20), info={"label": "ایموجی"})
    description: Mapped[str | None] = mapped_column(Text, info={"label": "توضیح"})
    order: Mapped[int] = mapped_column(Integer, default=0, info={"label": "ترتیب"})
    default_probability: Mapped[int] = mapped_column(Integer, default=0, info={"label": "احتمال موفقیت"})
    stagnant_days: Mapped[int | None] = mapped_column(Integer, info={"label": "شاخص راکد"})
    rotten_days: Mapped[int | None] = mapped_column(Integer, info={"label": "شاخص فاسد"})
    is_final: Mapped[bool] = mapped_column(Boolean, default=False, info={"label": "مرحله پایانی"})
    cadence_template_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))   # Module 9
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class LostReason(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "lost_reasons"
    name: Mapped[str] = mapped_column(String(200))
    kind: Mapped[str] = mapped_column(String(10), default="deal")
    order: Mapped[int] = mapped_column(Integer, default=0)
    archived: Mapped[bool] = mapped_column(Boolean, default=False)


class Source(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "sources"
    name: Mapped[str] = mapped_column(String(200))
    cost_per_month: Mapped[int] = mapped_column(BigInteger, default=0)
    order: Mapped[int] = mapped_column(Integer, default=0)
    archived: Mapped[bool] = mapped_column(Boolean, default=False)


class Tag(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "tags"
    name: Mapped[str] = mapped_column(String(100))
    color: Mapped[str] = mapped_column(String(20), default="#64748b")
    __table_args__ = (UniqueConstraint("tenant_id", "name", name="uq_tags_tenant_name"),)


class PipelineItem(IdMixin, TenantMixin, TimestampMixin, SoftDeleteMixin, Base):
    __tablename__ = "pipeline_items"
    __audited__ = True
    __display__ = "title"
    kind: Mapped[str] = mapped_column(String(10), index=True, info={"label": "نوع", "labels": KINDS})
    number: Mapped[int] = mapped_column(BigInteger, info={"label": "شماره"})
    title: Mapped[str] = mapped_column(String(300), info={"label": "عنوان"})
    pipeline_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("pipelines.id"), index=True, info={"label": "کاریز"})
    stage_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("stages.id"), index=True, info={"label": "مرحله"})
    status: Mapped[str] = mapped_column(String(10), default="open", index=True,
                                        info={"label": "وضعیت", "labels": STATUSES})
    owner_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), index=True, info={"label": "مسئول"})
    related_user_ids: Mapped[list[uuid.UUID]] = mapped_column(ARRAY(UUID(as_uuid=True)), default=list,
                                                              info={"label": "کاربران مرتبط", "ref": "User"})
    person_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("people.id"), index=True, info={"label": "شخص"})
    company_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("companies.id"), index=True,
                                                         info={"label": "شرکت"})
    source_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("sources.id"), info={"label": "شیوه آشنایی"})
    referrer_person_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("people.id"), info={"label": "معرف"})
    tags: Mapped[list[uuid.UUID]] = mapped_column(ARRAY(UUID(as_uuid=True)), default=list,
                                                  info={"label": "برچسب", "ref": "Tag"})
    description: Mapped[str | None] = mapped_column(Text, info={"label": "توضیحات"})
    custom: Mapped[dict] = mapped_column(JSONB, default=dict, info={"label": "فیلدهای اضافه"})
    priority: Mapped[str] = mapped_column(String(10), default="normal", info={"label": "اولویت", "labels": PRIORITIES})
    external_ref: Mapped[str | None] = mapped_column(String(150), info={"label": "شناسه خارجی"})
    legacy_didar_id: Mapped[str | None] = mapped_column(String(60), index=True)
    stage_entered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow,
                                                       info={"label": "تاریخ ورود به مرحله"})
    won_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), info={"label": "تاریخ موفق"})
    lost_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), info={"label": "تاریخ شکست"})
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), info={"label": "تاریخ بستن"})
    lost_reason_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("lost_reasons.id"),
                                                             info={"label": "دلیل شکست"})
    lost_note: Mapped[str | None] = mapped_column(Text, info={"label": "توضیح شکست"})
    probability: Mapped[int | None] = mapped_column(Integer, info={"label": "احتمال موفقیت"})
    probability_manual: Mapped[bool] = mapped_column(Boolean, default=False)
    expected_close_date: Mapped[date | None] = mapped_column(Date, info={"label": "تاریخ احتمالی بستن"})
    amount: Mapped[int] = mapped_column(BigInteger, default=0, info={"label": "مبلغ"})
    amount_manual: Mapped[bool] = mapped_column(Boolean, default=False)
    currency: Mapped[str] = mapped_column(String(10), default="IRR", info={"label": "نوع ارز"})
    payment_status: Mapped[str] = mapped_column(String(10), default="unpaid",
                                                info={"label": "وضعیت پرداخت", "labels": PAYMENT_STATUSES})
    # health flags: columns exist now; Module 5 (Part 4) fills next/overdue/score from activities.
    has_next_activity: Mapped[bool] = mapped_column(Boolean, default=False)
    has_overdue: Mapped[bool] = mapped_column(Boolean, default=False)
    is_stagnant: Mapped[bool] = mapped_column(Boolean, default=False)
    is_rotten: Mapped[bool] = mapped_column(Boolean, default=False)
    health_score: Mapped[int | None] = mapped_column(Integer)
    last_activity_done_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    next_activity_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), info={"label": "ایجادکننده"})
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    search_text: Mapped[str] = mapped_column(Text, default="")

    __table_args__ = (
        UniqueConstraint("tenant_id", "kind", "number", name="uq_items_tenant_kind_number"),
        Index("uq_items_external_ref", "tenant_id", "external_ref", unique=True,
              postgresql_where="external_ref IS NOT NULL"),
        Index("ix_items_board", "tenant_id", "pipeline_id", "status", "stage_id"),
        Index("ix_items_search_trgm", "search_text", postgresql_using="gin",
              postgresql_ops={"search_text": "gin_trgm_ops"}),
    )


class ItemPerson(IdMixin, TenantMixin, Base):
    __tablename__ = "item_people"
    item_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("pipeline_items.id", ondelete="CASCADE"), index=True)
    person_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("people.id", ondelete="CASCADE"), index=True)
    role: Mapped[str | None] = mapped_column(String(100))
    __table_args__ = (UniqueConstraint("item_id", "person_id", name="uq_item_people_pair"),)


class ItemLink(IdMixin, TenantMixin, Base):
    __tablename__ = "item_links"
    item_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("pipeline_items.id", ondelete="CASCADE"), index=True)
    linked_item_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("pipeline_items.id", ondelete="CASCADE"),
                                                      index=True)
    __table_args__ = (UniqueConstraint("item_id", "linked_item_id", name="uq_item_links_pair"),)


class DealLine(IdMixin, TenantMixin, Base):
    __tablename__ = "deal_lines"
    item_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("pipeline_items.id", ondelete="CASCADE"), index=True)
    product_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("products.id", ondelete="SET NULL"), index=True)
    title_snapshot: Mapped[str] = mapped_column(String(300))
    qty: Mapped[float] = mapped_column(Numeric(14, 3), default=1)
    unit_price: Mapped[int] = mapped_column(BigInteger, default=0)
    discount_type: Mapped[str] = mapped_column(String(10), default="amount")     # amount | percent
    discount_value: Mapped[float] = mapped_column(Numeric(14, 2), default=0)
    tax_percent: Mapped[float] = mapped_column(Numeric(5, 2), default=0)
    line_total: Mapped[int] = mapped_column(BigInteger, default=0)
    order: Mapped[int] = mapped_column(Integer, default=0)


class StageHistory(IdMixin, TenantMixin, Base):
    __tablename__ = "stage_history"
    item_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("pipeline_items.id", ondelete="CASCADE"), index=True)
    from_stage_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    to_stage_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    from_pipeline_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    to_pipeline_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    moved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    moved_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    actor_type: Mapped[str] = mapped_column(String(20), default="user")


class Pin(IdMixin, TenantMixin, Base):
    __tablename__ = "pins"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    entity_type: Mapped[str] = mapped_column(String(30))
    entity_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    __table_args__ = (UniqueConstraint("user_id", "entity_type", "entity_id", name="uq_pins_triple"),)
