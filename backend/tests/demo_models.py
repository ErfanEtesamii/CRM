"""Test-only owned entity standing in for deals/people until Modules 3-4 exist.
It has everything visibility, audit, filters and deactivation need: owner, related users,
a stage FK, tag array, attachments, amount, status enum, custom JSONB."""
from datetime import date, datetime
import uuid

from sqlalchemy import BigInteger, Date, DateTime, ForeignKey, String
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.base import Base, IdMixin, SoftDeleteMixin, TenantMixin, TimestampMixin


class DemoStage(IdMixin, TenantMixin, Base):
    __tablename__ = "test_demo_stages"
    name: Mapped[str] = mapped_column(String(100))


class DemoTag(IdMixin, TenantMixin, Base):
    __tablename__ = "test_demo_tags"
    name: Mapped[str] = mapped_column(String(100))


class DemoItem(IdMixin, TenantMixin, TimestampMixin, SoftDeleteMixin, Base):
    __tablename__ = "test_demo_items"
    __audited__ = True
    __display__ = "title"
    title: Mapped[str] = mapped_column(String(200), info={"label": "عنوان"})
    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), info={"label": "مسئول"})
    related_user_ids: Mapped[list[uuid.UUID]] = mapped_column(ARRAY(UUID(as_uuid=True)), default=list,
                                                              info={"label": "کاربران مرتبط", "ref": "User"})
    stage_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("test_demo_stages.id"), info={"label": "مرحله"})
    tags: Mapped[list[uuid.UUID]] = mapped_column(ARRAY(UUID(as_uuid=True)), default=list,
                                                  info={"label": "برچسب‌ها", "ref": DemoTag})
    attachments: Mapped[list] = mapped_column(JSONB, default=list, info={"label": "پیوست‌ها", "attachments": True})
    amount: Mapped[int | None] = mapped_column(BigInteger, info={"label": "مبلغ"})
    status: Mapped[str] = mapped_column(String(20), default="open",
                                        info={"label": "وضعیت", "labels": {"open": "باز", "won": "موفق", "lost": "ناموفق"}})
    city: Mapped[str | None] = mapped_column(String(100), info={"label": "شهر"})
    due_on: Mapped[date | None] = mapped_column(Date, info={"label": "سررسید"})
    happened_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), info={"label": "زمان"})
    vip: Mapped[bool | None] = mapped_column(info={"label": "ویژه"})
    custom: Mapped[dict] = mapped_column(JSONB, default=dict)
    search_text: Mapped[str] = mapped_column(String, default="")


class DemoPersonChild(IdMixin, TenantMixin, Base):
    """Stands in for deals/activities/SMS rows pointing at a person until Modules 4-7."""
    __tablename__ = "test_demo_person_children"
    person_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("people.id"))
    title: Mapped[str] = mapped_column(String(100), default="")


class DemoClubAccount(IdMixin, TenantMixin, Base):
    """Stands in for the Module 8 club account (points balance per person)."""
    __tablename__ = "test_demo_club_accounts"
    person_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("people.id"))
    points: Mapped[int] = mapped_column(BigInteger, default=0)
