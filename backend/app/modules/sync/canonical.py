"""Canonical order shape and the adapter contract (SPEC 10.2). to_canonical is a pure function."""
from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Protocol


@dataclass
class Line:
    sku: str | None
    external_product_id: str | None
    title: str
    qty: int
    unit_price: int
    discount: int = 0


@dataclass
class CanonicalOrder:
    external_id: str
    created_at_utc: datetime
    status: str = "new"
    customer_name_raw: str = ""
    mobile: str | None = None
    email: str | None = None
    address: str | None = None
    city: str | None = None
    lines: list[Line] = field(default_factory=list)
    shipping: int = 0
    total: int = 0
    paid: bool = False
    payment_method: str = "marketplace"
    express: bool = False
    coupon_codes: list[str] = field(default_factory=list)
    referral_code: str | None = None
    notes: str = ""

    def to_json(self) -> dict:
        d = asdict(self)
        d["created_at_utc"] = self.created_at_utc.isoformat()
        return d


class OrderSource(Protocol):
    key: str

    async def fetch_since(self, cursor: dict | None) -> tuple[list[dict], dict | None]: ...

    def to_canonical(self, raw: dict) -> CanonicalOrder: ...
