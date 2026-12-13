"""Module 3 tables: people, companies, their phones/emails/addresses, groups, follow-up
rules, merge candidates and the customer-360 materialised stats (SPEC 3.1)."""
from datetime import date, datetime
import uuid

from sqlalchemy import BigInteger, Boolean, Date, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.base import Base, IdMixin, SoftDeleteMixin, TenantMixin, TimestampMixin, utcnow

GENDER_LABELS = {"male": "آقا", "female": "خانم"}
PHONE_KINDS = {"mobile": "موبایل", "phone": "تلفن", "fax": "فکس", "whatsapp": "واتس‌اپ"}
PERIODS = {"weekly": "هفتگی", "biweekly": "دو هفته یک‌بار", "monthly": "ماهانه", "quarterly": "سه‌ماهه",
           "semiannual": "شش‌ماهه", "yearly": "سالانه"}
OWNER_TYPES = ("person", "company")


class Person(IdMixin, TenantMixin, TimestampMixin, SoftDeleteMixin, Base):
    __tablename__ = "people"
    legacy_didar_id: Mapped[str | None] = mapped_column(String(60), index=True)
    __audited__ = True
    __display__ = "display_name"
    auto_code: Mapped[int] = mapped_column(BigInteger, index=True, info={"label": "کد اتوماتیک"})
    manual_code: Mapped[str | None] = mapped_column(String(50), index=True, info={"label": "کد دستی"})
    first_name: Mapped[str | None] = mapped_column(String(100), info={"label": "نام"})
    last_name: Mapped[str | None] = mapped_column(String(150), info={"label": "نام خانوادگی"})
    name_raw: Mapped[str | None] = mapped_column(String(300), info={"label": "نام اصلی (فینگلیش)"})
    display_name: Mapped[str] = mapped_column(String(300), default="", info={"label": "نام نمایشی"})
    display_name_locked: Mapped[bool] = mapped_column(Boolean, default=False, info={"label": "نام اصلاح‌شده"})
    job_title: Mapped[str | None] = mapped_column(String(150), info={"label": "سمت"})
    owner_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), index=True, info={"label": "مسئول"})
    related_user_ids: Mapped[list[uuid.UUID]] = mapped_column(ARRAY(UUID(as_uuid=True)), default=list,
                                                              info={"label": "کاربران مرتبط", "ref": "User"})
    vip: Mapped[bool] = mapped_column(Boolean, default=False, info={"label": "VIP"})
    birthday: Mapped[date | None] = mapped_column(Date, info={"label": "تاریخ تولد"})
    gender: Mapped[str | None] = mapped_column(String(10), info={"label": "جنسیت", "labels": GENDER_LABELS})
    source_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), info={"label": "شیوه آشنایی"})
    referrer_person_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("people.id", ondelete="SET NULL"),
                                                                 info={"label": "معرف"})
    avatar: Mapped[str | None] = mapped_column(String(500), info={"label": "عکس"})
    notes_summary: Mapped[str | None] = mapped_column(Text, info={"label": "توضیحات"})
    custom: Mapped[dict] = mapped_column(JSONB, default=dict, info={"label": "فیلدهای اضافه"})
    search_text: Mapped[str] = mapped_column(Text, default="")
    search_name: Mapped[str] = mapped_column(String(300), default="")
    club_member_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))     # Module 8
    rfm_segment: Mapped[str | None] = mapped_column(String(30))                      # Module 11
    rfm_r: Mapped[int | None] = mapped_column(Integer)
    rfm_f: Mapped[int | None] = mapped_column(Integer)
    rfm_m: Mapped[int | None] = mapped_column(Integer)
    rfm_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    system_key: Mapped[str | None] = mapped_column(String(50))     # placeholder people, e.g. digikala_fbd
    merged_into_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), info={"label": "ادغام‌شده در"})
    import_job_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), info={"label": "ایجادکننده"})

    __table_args__ = (
        Index("ix_people_search_name_trgm", "search_name", postgresql_using="gin",
              postgresql_ops={"search_name": "gin_trgm_ops"}),
        Index("ix_people_search_text_trgm", "search_text", postgresql_using="gin",
              postgresql_ops={"search_text": "gin_trgm_ops"}),
        UniqueConstraint("tenant_id", "auto_code", name="uq_people_tenant_code"),
    )


class Company(IdMixin, TenantMixin, TimestampMixin, SoftDeleteMixin, Base):
    __tablename__ = "companies"
    legacy_didar_id: Mapped[str | None] = mapped_column(String(60), index=True)
    __audited__ = True
    __display__ = "name"
    auto_code: Mapped[int] = mapped_column(BigInteger, index=True, info={"label": "کد اتوماتیک"})
    manual_code: Mapped[str | None] = mapped_column(String(50), info={"label": "کد دستی"})
    name: Mapped[str] = mapped_column(String(300), info={"label": "نام"})
    economic_code: Mapped[str | None] = mapped_column(String(30), info={"label": "کد اقتصادی"})
    national_id: Mapped[str | None] = mapped_column(String(30), info={"label": "شناسه ملی"})
    registration_no: Mapped[str | None] = mapped_column(String(30), info={"label": "شماره ثبت"})
    industry: Mapped[str | None] = mapped_column(String(150), info={"label": "صنعت"})
    owner_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), index=True, info={"label": "مسئول"})
    related_user_ids: Mapped[list[uuid.UUID]] = mapped_column(ARRAY(UUID(as_uuid=True)), default=list,
                                                              info={"label": "کاربران مرتبط", "ref": "User"})
    vip: Mapped[bool] = mapped_column(Boolean, default=False, info={"label": "VIP"})
    notes_summary: Mapped[str | None] = mapped_column(Text, info={"label": "توضیحات"})
    custom: Mapped[dict] = mapped_column(JSONB, default=dict, info={"label": "فیلدهای اضافه"})
    search_text: Mapped[str] = mapped_column(Text, default="")
    search_name: Mapped[str] = mapped_column(String(300), default="")
    merged_into_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), info={"label": "ادغام‌شده در"})
    import_job_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), info={"label": "ایجادکننده"})

    __table_args__ = (
        Index("ix_companies_search_name_trgm", "search_name", postgresql_using="gin",
              postgresql_ops={"search_name": "gin_trgm_ops"}),
        UniqueConstraint("tenant_id", "auto_code", name="uq_companies_tenant_code"),
    )


class ContactPhone(IdMixin, TenantMixin, Base):
    """SPEC `person_phones`; shared by people and companies through owner_type/owner_id."""
    __tablename__ = "person_phones"
    owner_type: Mapped[str] = mapped_column(String(10), default="person")
    owner_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), index=True)
    kind: Mapped[str] = mapped_column(String(10), default="mobile")
    number_raw: Mapped[str] = mapped_column(String(50))
    number_norm: Mapped[str] = mapped_column(String(30), index=True)
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False)
    sms_opt_out: Mapped[bool] = mapped_column(Boolean, default=False)
    is_shared: Mapped[bool] = mapped_column(Boolean, default=False)   # family phone: sync never auto-attaches


class ContactEmail(IdMixin, TenantMixin, Base):
    __tablename__ = "person_emails"
    owner_type: Mapped[str] = mapped_column(String(10), default="person")
    owner_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), index=True)
    email: Mapped[str] = mapped_column(String(200), index=True)
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False)


class Address(IdMixin, TenantMixin, Base):
    __tablename__ = "addresses"
    owner_type: Mapped[str] = mapped_column(String(10))
    owner_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), index=True)
    title: Mapped[str | None] = mapped_column(String(100))
    province: Mapped[str | None] = mapped_column(String(100))
    city: Mapped[str | None] = mapped_column(String(100), index=True)
    county: Mapped[str | None] = mapped_column(String(100))
    address_line: Mapped[str | None] = mapped_column(Text)
    postal_code: Mapped[str | None] = mapped_column(String(20))
    is_default: Mapped[bool] = mapped_column(Boolean, default=False)


class PersonCompany(IdMixin, TenantMixin, Base):
    __tablename__ = "person_company"
    person_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("people.id", ondelete="CASCADE"), index=True)
    company_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    role: Mapped[str | None] = mapped_column(String(150))
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False)
    __table_args__ = (UniqueConstraint("person_id", "company_id", name="uq_person_company_pair"),)


class ContactGroup(IdMixin, TenantMixin, TimestampMixin, Base):
    """SPEC `person_groups` (entity=person) and the company equivalent (entity=company)."""
    __tablename__ = "person_groups"
    __audited__ = True
    __display__ = "name"
    entity: Mapped[str] = mapped_column(String(10), default="person", info={"label": "نوع"})
    name: Mapped[str] = mapped_column(String(150), info={"label": "نام"})
    sort: Mapped[int] = mapped_column(Integer, default=0)


class ContactGroupMember(TenantMixin, Base):
    __tablename__ = "person_group_members"
    group_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("person_groups.id", ondelete="CASCADE"), primary_key=True)
    member_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, index=True)


class FollowupRule(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "followup_rules"
    entity: Mapped[str] = mapped_column(String(10))
    entity_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), index=True)
    period: Mapped[str] = mapped_column(String(12))
    activity_type_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))   # Module 5
    owner_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    next_due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    __table_args__ = (UniqueConstraint("entity", "entity_id", name="uq_followup_entity"),)


class MergeCandidate(IdMixin, TenantMixin, Base):
    __tablename__ = "merge_candidates"
    entity: Mapped[str] = mapped_column(String(10))
    a_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), index=True)
    b_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), index=True)
    score: Mapped[int] = mapped_column(Integer)
    reasons: Mapped[list] = mapped_column(JSONB, default=list)
    status: Mapped[str] = mapped_column(String(10), default="open", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    resolved_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (UniqueConstraint("entity", "a_id", "b_id", name="uq_merge_pair"),)


class CustomerStats(TenantMixin, Base):
    """Customer 360 numbers (SPEC 3.3 step 5): refreshed by events and nightly, never on page load."""
    __tablename__ = "customer_stats"
    person_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("people.id", ondelete="CASCADE"), primary_key=True)
    ltv: Mapped[int] = mapped_column(BigInteger, default=0)
    orders_count: Mapped[int] = mapped_column(Integer, default=0)
    avg_order: Mapped[int] = mapped_column(BigInteger, default=0)
    last_purchase_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    channels: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    refreshed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
