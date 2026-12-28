"""Order automation: marketplace connections (the API panel), the single settings/state row of the
embedded Order Sync engine, and the Didar CustomerCode -> person map the engine relies on."""
import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.base import Base, IdMixin, TenantMixin, TimestampMixin


class ApiConnection(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "api_connections"
    provider: Mapped[str] = mapped_column(String(30))
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    config_enc: Mapped[str | None] = mapped_column(Text)       # app.core.secrets
    __table_args__ = (UniqueConstraint("tenant_id", "provider", name="uq_api_connections_provider"),)


class OrderSyncState(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "order_sync_state"
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    config_enc: Mapped[str | None] = mapped_column(Text)       # panel settings (messenger tokens included)
    token_enc: Mapped[str | None] = mapped_column(Text)        # the engine's key for the Didar-compatible API
    webhook_token_enc: Mapped[str | None] = mapped_column(Text)
    restart_nonce: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[dict] = mapped_column(JSONB, default=dict)  # written by the runner
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    log_tail: Mapped[str | None] = mapped_column(Text)
    __table_args__ = (UniqueConstraint("tenant_id", name="uq_order_sync_state_tenant"),)


class ContactCode(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "order_sync_contact_codes"
    code: Mapped[str] = mapped_column(String(200))
    person_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("people.id", ondelete="CASCADE"), index=True)
    __table_args__ = (UniqueConstraint("tenant_id", "code", name="uq_order_sync_contact_code"),)
