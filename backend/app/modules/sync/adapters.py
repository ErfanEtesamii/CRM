"""Marketplace adapters (SPEC 10.2).

IMPORTANT: field names below follow each platform's public seller API as documented/observed; they MUST be checked against
recorded real responses from the running Order Sync service (tests/fixtures) before go-live. `to_canonical` tolerates
alternative key spellings through `_g`, so a small fixture mismatch degrades to a failed order in the queue, never to a crash."""
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Awaitable, Callable

from app.modules.sync.canonical import CanonicalOrder, Line

UTC = timezone.utc
TEHRAN = timezone(timedelta(hours=3, minutes=30))
HttpGet = Callable[[str, dict, dict], Awaitable[tuple[int, Any]]]        # url, headers, params -> (status, json)


async def default_get(url: str, headers: dict, params: dict):
    import httpx
    async with httpx.AsyncClient(timeout=30) as c:
        r = await c.get(url, headers=headers, params=params)
    try:
        return r.status_code, r.json()
    except ValueError:
        return r.status_code, None


HTTP_GET: HttpGet = default_get          # tests replace this


def _g(d: dict | None, *keys, default=None):
    for k in keys:
        cur: Any = d
        for part in k.split("."):
            cur = cur.get(part) if isinstance(cur, dict) else None
            if cur is None:
                break
        if cur not in (None, ""):
            return cur
    return default


def _int(v) -> int:
    try:
        return int(round(float(str(v).replace(",", ""))))
    except (TypeError, ValueError):
        return 0


def norm_mobile(v) -> str | None:
    if not v:
        return None
    s = str(v).translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789"))
    s = re.sub(r"\D", "", s)
    if s.startswith("0098"):
        s = s[4:]
    elif s.startswith("98") and len(s) == 12:
        s = s[2:]
    if len(s) == 10 and s.startswith("9"):
        s = "0" + s
    return s if re.fullmatch(r"09\d{9}", s) else None


def parse_dt(v, mode: str = "utc") -> datetime:
    """ISO strings; naive values are Tehran time when mode == naive_tehran (SnappShop), UTC otherwise."""
    if isinstance(v, (int, float)):
        return datetime.fromtimestamp(v / 1000 if v > 1e11 else v, UTC)
    s = str(v).replace("Z", "+00:00").replace(" ", "T", 1)
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=TEHRAN if mode == "naive_tehran" else UTC)
    return dt.astimezone(UTC)


class BaseSource:
    key = ""
    mode = "utc"
    express_markers = ("express", "اکسپرس")

    def __init__(self, config: dict | None = None, **opts):
        self.config = config or {}
        self.opts = opts

    def headers(self) -> dict:
        h = {}
        if self.config.get("token"):
            h["Authorization"] = self.config["token"]
        if self.config.get("user_agent"):
            h["User-Agent"] = self.config["user_agent"]
        return h

    async def _get(self, path: str, params: dict | None = None):
        base = (self.config.get("base_url") or "").rstrip("/")
        code, data = await HTTP_GET(f"{base}{path}", self.headers(), params or {})
        if code != 200:
            raise RuntimeError(f"HTTP {code} از {self.key}")
        return data

    def _is_express(self, *texts) -> bool:
        blob = " ".join(str(t or "") for t in texts).lower()
        return any(m in blob for m in self.express_markers)


# ------------------------------------------------------------------ WooCommerce (farazhonar.com)

class WooSource(BaseSource):
    key = "woo"

    async def fetch_since(self, cursor):
        after = (cursor or {}).get("after")
        params = {"per_page": 50, "orderby": "date", "order": "asc"}
        if after:
            params["after"] = after
        data = await self._get("/wp-json/wc/v3/orders", params) or []
        new = max([_g(o, "date_created_gmt") or "" for o in data], default=after or "") or after
        return data, {"after": new}

    def to_canonical(self, raw):
        b = raw.get("billing") or {}
        lines = [Line(sku=li.get("sku") or None, external_product_id=str(li.get("product_id") or ""), title=li.get("name") or "",
                      qty=int(li.get("quantity") or 1), unit_price=_int(li.get("price")),
                      discount=max(_int(li.get("subtotal")) - _int(li.get("total")), 0)) for li in raw.get("line_items", [])]
        meta = {m.get("key"): m.get("value") for m in raw.get("meta_data", []) if isinstance(m, dict)}
        ship = " ".join(s.get("method_title", "") for s in raw.get("shipping_lines", []))
        return CanonicalOrder(
            external_id=str(raw["id"]), created_at_utc=parse_dt(raw.get("date_created_gmt") or raw.get("date_created"), "utc"),
            status=raw.get("status", "new"), customer_name_raw=f"{b.get('first_name', '')} {b.get('last_name', '')}".strip(),
            mobile=norm_mobile(b.get("phone")), email=b.get("email") or None,
            address=", ".join(x for x in (b.get("address_1"), b.get("address_2")) if x) or None, city=b.get("city") or None,
            lines=lines, shipping=_int(raw.get("shipping_total")), total=_int(raw.get("total")),
            paid=bool(raw.get("date_paid")) or raw.get("status") in ("processing", "completed"),
            payment_method=raw.get("payment_method_title") or raw.get("payment_method") or "online",
            express=self._is_express(ship), coupon_codes=[c.get("code") for c in raw.get("coupon_lines", []) if c.get("code")],
            referral_code=meta.get("referral_code"), notes=raw.get("customer_note") or "")


# ------------------------------------------------------------------ Digikala (two stores) and FBD

class DigikalaSource(BaseSource):
    key = "digikala1"

    def headers(self):
        h = super().headers()
        h["Authorization"] = self.config.get("token", "")
        h["User-Agent"] = self.config.get("user_agent") or "DigikalaTrustedBot/SelfToken"
        return h

    async def fetch_since(self, cursor):
        page = (cursor or {}).get("since")
        data = await self._get("/api/v1/orders/", {"since": page} if page else {})
        items = _g(data, "data.items", "items", default=[]) or []
        newest = max([_g(o, "created_at", default="") for o in items], default=page or "") or page
        return items, {"since": newest}

    def to_canonical(self, raw):
        items = _g(raw, "items", "order_items", default=[]) or []
        lines = [Line(sku=str(_g(i, "seller_sku", "sku", default="")) or None,
                      external_product_id=str(_g(i, "variant_id", "product_variant_id", "dkpc", default="")),
                      title=_g(i, "title", "product_title", default=""), qty=int(_g(i, "quantity", "count", default=1)),
                      unit_price=_int(_g(i, "selling_price", "price", "unit_price", default=0)) // 1,
                      discount=_int(_g(i, "discount", default=0))) for i in items]
        total = _int(_g(raw, "total_price", "payable", default=sum(ln.qty * ln.unit_price - ln.discount for ln in lines)))
        return CanonicalOrder(
            external_id=str(_g(raw, "order_id", "id")), created_at_utc=parse_dt(_g(raw, "created_at", "order_date"), self.mode),
            status=str(_g(raw, "status", default="new")),
            customer_name_raw=_g(raw, "customer.name", "customer_name", default=""),
            mobile=norm_mobile(_g(raw, "customer.mobile", "customer.phone", "mobile")),
            address=_g(raw, "address.full", "address", default=None) if isinstance(_g(raw, "address"), str) else _g(raw, "address.full"),
            city=_g(raw, "address.city", "city"), lines=lines, shipping=_int(_g(raw, "shipping_cost", default=0)), total=total,
            paid=True, payment_method="digikala", express=bool(_g(raw, "is_express", default=False)), notes=_g(raw, "note", default="") or "")


class Digikala2Source(DigikalaSource):
    key = "digikala2"


class DigikalaFbdSource(DigikalaSource):
    """Fulfilled-by-Digikala warehouse orders: no customer, so the sync loop uses the placeholder person."""
    key = "digikala_fbd"

    def to_canonical(self, raw):
        co = super().to_canonical(raw)
        co.customer_name_raw, co.mobile, co.address, co.city = "", None, None, None
        return co


# ------------------------------------------------------------------ Basalam

class BasalamSource(BaseSource):
    key = "basalam"

    async def fetch_since(self, cursor):
        since = (cursor or {}).get("since")
        data = await self._get("/v3/vendors/orders", {"created_at_from": since} if since else {})
        items = _g(data, "data", "orders", default=[]) or []
        newest = max([_g(o, "created_at", default="") for o in items], default=since or "") or since
        return items, {"since": newest}

    def to_canonical(self, raw):
        items = _g(raw, "items", "products", default=[]) or []
        lines = [Line(sku=str(_g(i, "sku", default="")) or None, external_product_id=str(_g(i, "product.id", "product_id", default="")),
                      title=_g(i, "product.title", "title", default=""), qty=int(_g(i, "quantity", default=1)),
                      unit_price=_int(_g(i, "price", "unit_price", default=0)), discount=_int(_g(i, "discount", default=0))) for i in items]
        return CanonicalOrder(
            external_id=str(_g(raw, "id", "order_id")), created_at_utc=parse_dt(_g(raw, "created_at"), "utc"),
            customer_name_raw=_g(raw, "customer.name", "customer.full_name", default=""), mobile=norm_mobile(_g(raw, "customer.mobile", "customer.phone")),
            address=_g(raw, "shipping.address", "address"), city=_g(raw, "shipping.city", "city"), lines=lines,
            shipping=_int(_g(raw, "shipping_cost", default=0)), total=_int(_g(raw, "total", "total_price", default=0)),
            paid=True, payment_method="basalam", notes=_g(raw, "note", default="") or "")


# ------------------------------------------------------------------ SnappShop (two vendors)

class SnappShopSource(BaseSource):
    key = "snappshop_farazhonar"
    mode = "naive_tehran"                     # SnappShop sends naive Tehran times

    async def fetch_since(self, cursor):
        since = (cursor or {}).get("since")
        data = await self._get("/vendor/orders", {"from": since} if since else {})
        orders = _g(data, "data", "orders", default=[]) or []
        titles: dict[str, str] = {}
        for o in orders:
            for it in _g(o, "items", default=[]) or []:
                if str(_g(it, "sku", default="0")) == "0" and not _g(it, "title", "name") and _g(it, "product_id", "id"):
                    pid = str(_g(it, "product_id", "id"))
                    if pid not in titles:
                        p = await self._get(f"/vendor/products/{pid}")
                        titles[pid] = _g(p, "data.title", "title", "data.name", default="") or ""
            o["_titles"] = titles
        newest = max([_g(o, "created_at", default="") for o in orders], default=since or "") or since
        return orders, {"since": newest}

    def to_canonical(self, raw):
        titles = raw.get("_titles") or {}
        lines = []
        for it in _g(raw, "items", default=[]) or []:
            pid = str(_g(it, "product_id", "id", default=""))
            sku = str(_g(it, "sku", default="")) or None
            title = _g(it, "title", "name") or titles.get(pid) or ""
            if sku == "0":
                sku = None                   # never map "item 0" to one shared product; the title / mapping queue decides
            if not title:
                title = f"SNAPP:{pid}"       # unresolved title -> unmapped product -> mapping queue
            lines.append(Line(sku=sku, external_product_id=pid or None, title=title, qty=int(_g(it, "quantity", "count", default=1)),
                              unit_price=_int(_g(it, "price", "unit_price", default=0)), discount=_int(_g(it, "discount", default=0))))
        return CanonicalOrder(
            external_id=str(_g(raw, "order_id", "id")), created_at_utc=parse_dt(_g(raw, "created_at"), self.mode),
            customer_name_raw=_g(raw, "customer.name", "customer_name", default=""), mobile=norm_mobile(_g(raw, "customer.mobile", "mobile")),
            address=_g(raw, "address", "customer.address"), city=_g(raw, "city", "customer.city"), lines=lines,
            shipping=_int(_g(raw, "shipping", default=0)), total=_int(_g(raw, "total", "payable", default=0)), paid=True,
            payment_method="snappshop", express=self._is_express(_g(raw, "delivery_type", "shipping_method")), notes=_g(raw, "note", default="") or "")


class SnappShopKharatiSource(SnappShopSource):
    key = "snappshop_kharati"


# ------------------------------------------------------------------ Tapsishop

class TapsiShopSource(BaseSource):
    key = "tapsishop"

    async def fetch_since(self, cursor):
        since = (cursor or {}).get("since")
        data = await self._get("/api/orders", {"since": since} if since else {})
        orders = _g(data, "orders", "data", default=[]) or []
        newest = max([_g(o, "created_at", default="") for o in orders], default=since or "") or since
        return orders, {"since": newest}

    def to_canonical(self, raw):
        merged: dict[str, Line] = {}
        for it in _g(raw, "items", "products", default=[]) or []:
            pid = str(_g(it, "product_id", "id", default=""))
            key = pid or _g(it, "title", default="")
            qty = int(_g(it, "quantity", "count", default=1))
            if key in merged:                          # several units of one product: ONE line with the summed qty
                merged[key].qty += qty
            else:
                merged[key] = Line(sku=str(_g(it, "sku", default="")) or None, external_product_id=pid or None,
                                   title=_g(it, "title", "name", default=""), qty=qty,
                                   unit_price=_int(_g(it, "price", "unit_price", default=0)), discount=_int(_g(it, "discount", default=0)))
        return CanonicalOrder(
            external_id=str(_g(raw, "id", "order_id")), created_at_utc=parse_dt(_g(raw, "created_at"), "utc"),
            customer_name_raw=_g(raw, "customer.name", default=""), mobile=norm_mobile(_g(raw, "customer.mobile", "customer.phone")),
            address=_g(raw, "address"), city=_g(raw, "city"), lines=list(merged.values()), shipping=_int(_g(raw, "shipping", default=0)),
            total=_int(_g(raw, "total", default=0)), paid=True, payment_method="tapsishop", notes=_g(raw, "note", default="") or "")


ADAPTERS = {"woo": WooSource, "digikala1": DigikalaSource, "digikala2": Digikala2Source, "digikala_fbd": DigikalaFbdSource,
            "basalam": BasalamSource, "snappshop_farazhonar": SnappShopSource, "snappshop_kharati": SnappShopKharatiSource,
            "tapsishop": TapsiShopSource}
