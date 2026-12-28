"""Module 6 tables (SPEC 6.1): products and groups, stock, quotes (پیش‌فاکتور), invoices,
payments and billing settings."""
from datetime import date, datetime
import uuid

from sqlalchemy import (BigInteger, Boolean, Date, DateTime, ForeignKey, Index, Integer, Numeric, String, Text,
                        UniqueConstraint)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.base import Base, IdMixin, TenantMixin, TimestampMixin

WAREHOUSES = {"tehran": "تهران", "isfahan": "اصفهان", "digikala_fbd": "انبار دیجی‌کالا (FBD)"}
QUOTE_STATUSES = {"draft": "پیش‌نویس", "pending_approval": "در انتظار تأیید تخفیف", "sent": "ارسال‌شده",
                  "viewed": "دیده‌شده", "accepted": "پذیرفته‌شده", "rejected": "ردشده", "expired": "منقضی",
                  "superseded": "نسخه قدیمی"}
INVOICE_STATUSES = {"draft": "پیش‌نویس", "pending_approval": "در انتظار تأیید تخفیف", "issued": "صادرشده",
                    "partially_paid": "پرداخت ناقص", "paid": "پرداخت‌شده", "void": "باطل"}
PAYMENT_STATUSES = {"scheduled": "برنامه‌ریزی‌شده", "paid": "پرداخت‌شده", "overdue": "عقب‌افتاده",
                    "bounced": "برگشتی", "cancelled": "لغوشده"}
PAYMENT_METHODS = {"cash": "نقدی", "card_to_card": "کارت به کارت", "pos": "کارتخوان", "gateway": "درگاه",
                   "cheque": "چک", "marketplace": "بازار آنلاین"}


class ProductGroup(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "product_groups"
    __audited__ = True
    __label__ = "گروه محصول"
    name: Mapped[str] = mapped_column(String(200), info={"label": "نام"})
    parent_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("product_groups.id", ondelete="SET NULL"))
    order: Mapped[int] = mapped_column(Integer, default=0, info={"label": "ترتیب"})


class Product(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "products"
    legacy_didar_id: Mapped[str | None] = mapped_column(String(60), index=True)
    __audited__ = True
    __label__ = "محصول"
    __display__ = "title"
    code: Mapped[str] = mapped_column(String(300), info={"label": "کد"})   # marketplace codes can be a full title
    sku: Mapped[str | None] = mapped_column(String(100), info={"label": "SKU"})
    title: Mapped[str] = mapped_column(String(300), info={"label": "عنوان"})
    description: Mapped[str | None] = mapped_column(Text, info={"label": "توضیح"})
    group_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("product_groups.id", ondelete="SET NULL"),
                                                       index=True, info={"label": "گروه"})
    unit: Mapped[str] = mapped_column(String(30), default="عدد", info={"label": "واحد"})
    price: Mapped[int] = mapped_column(BigInteger, default=0, info={"label": "قیمت"})
    cost_price: Mapped[int] = mapped_column(BigInteger, default=0, info={"label": "قیمت تمام‌شده"})
    tax_percent: Mapped[float] = mapped_column(Numeric(5, 2), default=0, info={"label": "مالیات"})
    active: Mapped[bool] = mapped_column(Boolean, default=True, info={"label": "فعال"})
    discount_type: Mapped[str | None] = mapped_column(String(10), info={"label": "نوع تخفیف"})
    customer_discount_percent: Mapped[float] = mapped_column(Numeric(5, 2), default=0,
                                                             info={"label": "تخفیف مشتری"})
    image: Mapped[str | None] = mapped_column(String(300))
    marketplace_codes: Mapped[dict] = mapped_column(JSONB, default=dict)
    club_points_multiplier: Mapped[float] = mapped_column(Numeric(5, 2), default=1)      # Module 8
    custom: Mapped[dict] = mapped_column(JSONB, default=dict)
    import_job_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    search_text: Mapped[str] = mapped_column(Text, default="")
    __table_args__ = (
        UniqueConstraint("tenant_id", "code", name="uq_products_tenant_code"),
        Index("ix_products_search_trgm", "search_text", postgresql_using="gin",
              postgresql_ops={"search_text": "gin_trgm_ops"}),
    )


class StockLevel(IdMixin, TenantMixin, Base):
    __tablename__ = "stock_levels"
    product_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), index=True)
    warehouse: Mapped[str] = mapped_column(String(20))
    on_hand: Mapped[int] = mapped_column(Integer, default=0)
    reserved: Mapped[int] = mapped_column(Integer, default=0)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now().astimezone())
    source: Mapped[str] = mapped_column(String(20), default="manual")      # woo | manual | import
    __table_args__ = (UniqueConstraint("product_id", "warehouse", name="uq_stock_levels_product_wh"),)


class StockMove(IdMixin, TenantMixin, Base):
    __tablename__ = "stock_moves"
    product_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), index=True)
    warehouse: Mapped[str] = mapped_column(String(20))
    qty: Mapped[int] = mapped_column(Integer)                  # +/-
    reason: Mapped[str] = mapped_column(String(20))            # deal_won | deal_reopened | adjustment | sync
    ref: Mapped[str | None] = mapped_column(String(80), index=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now().astimezone())
    by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    note: Mapped[str | None] = mapped_column(String(300))


class _Doc:
    """Columns shared by quotes and invoices."""
    number: Mapped[str] = mapped_column(String(30), index=True)
    item_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("pipeline_items.id", ondelete="SET NULL"),
                                                      index=True)
    person_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("people.id", ondelete="SET NULL"), index=True)
    company_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("companies.id", ondelete="SET NULL"),
                                                         index=True)
    owner_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), index=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    issue_date: Mapped[date] = mapped_column(Date)
    lines: Mapped[list] = mapped_column(JSONB, default=list)                     # snapshot (6.4)
    subtotal: Mapped[int] = mapped_column(BigInteger, default=0)
    doc_discount: Mapped[int] = mapped_column(BigInteger, default=0)
    discount_total: Mapped[int] = mapped_column(BigInteger, default=0)
    tax_total: Mapped[int] = mapped_column(BigInteger, default=0)
    shipping: Mapped[int] = mapped_column(BigInteger, default=0)
    total: Mapped[int] = mapped_column(BigInteger, default=0)
    currency: Mapped[str] = mapped_column(String(10), default="IRR")
    exchange_rate: Mapped[float | None] = mapped_column(Numeric(18, 4))          # frozen at issue (6.4)
    buyer: Mapped[dict] = mapped_column(JSONB, default=dict)                     # name, mobile, address snapshot
    notes: Mapped[str | None] = mapped_column(Text)
    terms: Mapped[str | None] = mapped_column(Text)
    approved_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    max_discount_percent: Mapped[float] = mapped_column(Numeric(6, 2), default=0)
    pdf_key: Mapped[str | None] = mapped_column(String(300))
    pdf_hash: Mapped[str | None] = mapped_column(String(64))


class Quote(_Doc, IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "quotes"
    __audited__ = True
    __label__ = "پیش‌فاکتور"
    __display__ = "number"
    series_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), index=True)     # same for all versions
    version: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String(20), default="draft", info={"label": "وضعیت",
                                                                         "labels": QUOTE_STATUSES})
    valid_until: Mapped[date | None] = mapped_column(Date, info={"label": "اعتبار تا"})
    public_token: Mapped[str] = mapped_column(String(64), unique=True)
    payment_plan: Mapped[dict | None] = mapped_column(JSONB)                          # wizard settings (6.3.4)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    viewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    accepted_name: Mapped[str | None] = mapped_column(String(200))
    accepted_mobile: Mapped[str | None] = mapped_column(String(20))
    accepted_via: Mapped[str | None] = mapped_column(String(10))                      # public | staff
    invoice_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    __table_args__ = (UniqueConstraint("tenant_id", "number", "version", name="uq_quotes_number_version"),)


class Invoice(_Doc, IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "invoices"
    __audited__ = True
    __label__ = "فاکتور"
    __display__ = "number"
    status: Mapped[str] = mapped_column(String(20), default="draft", info={"label": "وضعیت",
                                                                         "labels": INVOICE_STATUSES})
    quote_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    paid_total: Mapped[int] = mapped_column(BigInteger, default=0)
    voided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    void_reason: Mapped[str | None] = mapped_column(String(300))
    __table_args__ = (UniqueConstraint("tenant_id", "number", name="uq_invoices_tenant_number"),)


class Payment(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "payments"
    __audited__ = True
    __label__ = "پرداخت"
    __display__ = "reference"
    item_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("pipeline_items.id", ondelete="SET NULL"),
                                                      index=True)
    invoice_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("invoices.id", ondelete="SET NULL"),
                                                         index=True)
    installment_no: Mapped[int | None] = mapped_column(Integer)
    amount: Mapped[int] = mapped_column(BigInteger, info={"label": "مبلغ"})
    due_date: Mapped[date | None] = mapped_column(Date, index=True, info={"label": "سررسید"})
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), info={"label": "زمان پرداخت"})
    method: Mapped[str | None] = mapped_column(String(20), info={"label": "روش", "labels": PAYMENT_METHODS})
    reference: Mapped[str | None] = mapped_column(String(100), info={"label": "شماره پیگیری"})
    cheque_no: Mapped[str | None] = mapped_column(String(50))
    cheque_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(12), default="scheduled", index=True,
                                        info={"label": "وضعیت", "labels": PAYMENT_STATUSES})
    approved_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    claimed_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))       # marked paid, awaiting approval
    claimed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    claimed_method: Mapped[str | None] = mapped_column(String(20))
    claimed_reference: Mapped[str | None] = mapped_column(String(100))
    gateway_txn: Mapped[str | None] = mapped_column(String(120))
    owner_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))        # who follows it up
    reminder_activity_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    reminder_sms_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    overdue_notified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    note: Mapped[str | None] = mapped_column(String(300))
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))


class QuoteOtp(IdMixin, TenantMixin, Base):
    __tablename__ = "quote_otps"
    quote_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("quotes.id", ondelete="CASCADE"), index=True)
    mobile: Mapped[str] = mapped_column(String(20))
    name: Mapped[str] = mapped_column(String(200))
    code_hash: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    used: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now().astimezone())


class BillingSettings(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "billing_settings"
    __audited__ = True
    __label__ = "تنظیمات مالی"
    seller_name: Mapped[str] = mapped_column(String(200), default="", info={"label": "نام حقوقی فروشنده"})
    economic_code: Mapped[str] = mapped_column(String(30), default="", info={"label": "کد اقتصادی"})
    national_id: Mapped[str] = mapped_column(String(30), default="", info={"label": "شناسه ملی"})
    postal_code: Mapped[str] = mapped_column(String(20), default="", info={"label": "کد پستی"})
    province: Mapped[str] = mapped_column(String(80), default="", info={"label": "استان"})
    city: Mapped[str] = mapped_column(String(80), default="", info={"label": "شهر"})
    county: Mapped[str] = mapped_column(String(80), default="", info={"label": "شهرستان"})
    address: Mapped[str] = mapped_column(String(400), default="", info={"label": "نشانی"})
    phone: Mapped[str] = mapped_column(String(40), default="", info={"label": "تلفن"})
    fax: Mapped[str] = mapped_column(String(40), default="", info={"label": "فکس"})
    logo_key: Mapped[str | None] = mapped_column(String(300))
    stamp_key: Mapped[str | None] = mapped_column(String(300))
    default_tax_percent: Mapped[float] = mapped_column(Numeric(5, 2), default=10, info={"label": "مالیات پیش‌فرض"})
    template_html: Mapped[str | None] = mapped_column(Text)
    paper: Mapped[str] = mapped_column(String(4), default="A4")
    multi_currency: Mapped[bool] = mapped_column(Boolean, default=False, info={"label": "چند ارزی"})
    display_currency: Mapped[str] = mapped_column(String(6), default="toman", info={"label": "واحد نمایش روی صفحه"})   # toman | rial — printed invoices keep their own currency/rates above
    rates: Mapped[dict] = mapped_column(JSONB, default=dict)                      # {"USD": 1000000, ...} Rial per unit
    discount_threshold: Mapped[float] = mapped_column(Numeric(5, 2), default=10,
                                                      info={"label": "حد تخفیف نیازمند تأیید (درصد)"})
    accept_is_won: Mapped[bool] = mapped_column(Boolean, default=True, info={"label": "پذیرش پیش‌فاکتور = موفق"})
    quote_valid_days: Mapped[int] = mapped_column(Integer, default=7, info={"label": "اعتبار پیش‌فاکتور (روز)"})
    default_terms: Mapped[str | None] = mapped_column(Text)
    reminder_before: Mapped[int] = mapped_column(Integer, default=2, info={"label": "یادآوری قبل از سررسید"})
    reminder_unit: Mapped[str] = mapped_column(String(6), default="days", info={"label": "واحد یادآوری"})
    reminder_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    reminder_sms_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    reminder_sms_template_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))        # Module 7
    gateway_driver: Mapped[str | None] = mapped_column(String(20))                # mock | zarinpal | idpay
    gateway_config: Mapped[dict] = mapped_column(JSONB, default=dict)
