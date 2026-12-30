"""کلاینت فقط‌خواندنی دیدار (فقط کتابخانه استاندارد پایتون، بدون نصب چیزی).

هر مسیری که در READ_PATHS نباشد رد می‌شود؛ یعنی این ابزارها نمی‌توانند چیزی در دیدار بسازند، تغییر دهند یا پاک کنند.
"""
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ZERO = "00000000-0000-0000-0000-000000000000"
WIDE = {"SearchFromTime": "1970-01-01T00:00:00.000Z", "SearchToTime": "2100-01-01T00:00:00.000Z"}

READ_PATHS = {
    "/User/List", "/pipeline/list/0", "/pipeline/list/1", "/Deal/GetLostReasons", "/Label/GetDealLabels",
    "/Label/GetCaseLabels", "/activity/GetActivityType", "/customfield/GetCustomfieldList", "/Source/GetList",
    "/Tag/GetTagList", "/Segment/GetList", "/product/categories", "/product/search", "/contact/PersonSearch",
    "/contact/CompanySearch", "/contact/GetContactDetail", "/deal/search_v2", "/deal/getdealdetail",
    "/Case/search", "/case/GetCaseDetail", "/activity/search", "/payment/Search", "/payment/GetBankAccounts",
    "/payment/GetGateways",
}
GET_PATHS = {"/Label/GetDealLabels", "/Label/GetCaseLabels"}


class DidarError(Exception):
    pass


def load_key() -> str:
    key = os.environ.get("DIDAR_API_KEY", "").strip()
    root = Path(__file__).resolve().parents[3]
    for env in (root / ".env", root / "backend" / "ordersync" / ".env"):
        if key or not env.exists():
            continue
        for line in env.read_text(encoding="utf-8-sig", errors="ignore").splitlines():
            if line.strip().startswith("DIDAR_API_KEY="):
                key = line.split("=", 1)[1].strip().strip('"').strip("'")
    if not key:
        raise SystemExit("کلید API دیدار پیدا نشد. متغیر محیطی DIDAR_API_KEY را تنظیم کنید.")
    return key


class Didar:
    def __init__(self, delay: float = 0.25):
        self.key = load_key()
        self.base = os.environ.get("DIDAR_BASE_URL", "https://app.didar.me/api").rstrip("/")
        self.delay = delay

    def call(self, path: str, body: dict | None = None, retries: int = 5):
        if path not in READ_PATHS:
            raise DidarError(f"مسیر «{path}» در فهرست فقط‌خواندنی نیست")
        url = f"{self.base}{path}?{urllib.parse.urlencode({'apikey': self.key})}"
        data = None if path in GET_PATHS else json.dumps(body or {}).encode()
        for attempt in range(retries):
            time.sleep(self.delay)
            req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json", "User-Agent": "faraz-crm-migration"})
            try:
                with urllib.request.urlopen(req, timeout=60) as r:
                    payload = json.loads(r.read().decode("utf-8-sig"))
                break
            except urllib.error.HTTPError as e:
                if e.code != 429 and e.code < 500 or attempt == retries - 1:
                    text = e.read().decode("utf-8", "replace")[:300].replace(self.key, "***")
                    raise DidarError(f"{path}: HTTP {e.code} {text}") from None
            except (urllib.error.URLError, TimeoutError, ConnectionError, ValueError) as e:
                if attempt == retries - 1:
                    raise DidarError(f"{path}: {str(e).replace(self.key, '***')}") from None
            time.sleep(2 ** attempt * 2)
        if isinstance(payload, dict) and payload.get("Error"):
            raise DidarError(f"{path}: {payload['Error']}")
        return payload.get("Response") if isinstance(payload, dict) and "Response" in payload else payload


def as_count(v) -> int | None:
    """TotalCount گاهی عدد، گاهی اعشاری و گاهی (در کارت‌ها) آرایه تک‌عضوی است."""
    if isinstance(v, list):
        v = v[0] if len(v) == 1 else None
    try:
        return None if v is None else int(float(v))
    except (TypeError, ValueError):
        return None


def rows_of(resp) -> tuple[list, int | None]:
    """شکل پاسخ‌ها یکسان نیست: آرایه، {List, TotalCount}، {Products} ..."""
    if isinstance(resp, list):
        return resp, None
    if isinstance(resp, dict):
        total = as_count(resp.get("TotalCount", resp.get("Total")))
        for k in ("List", "Items", "Products", "Activities", "Result"):
            if isinstance(resp.get(k), list):
                return resp[k], total
        lists = [v for v in resp.values() if isinstance(v, list)]
        return (lists[0] if len(lists) == 1 else []), total
    return [], None


def record_id(row: dict) -> str | None:
    return row.get("Id") or row.get("UserId") or row.get("ID")


# نام موجودیت -> (مسیر، فهرست Criteriaها؛ نتیجه همه آن‌ها با Id یکی می‌شود)
SEARCHES = {
    "persons": ("/contact/PersonSearch", [{**WIDE, "IsDeleted": False, "IsPinned": False, "IsVIP": -1, "LeadType": -1}]),
    "companies": ("/contact/CompanySearch", [{**WIDE, "IsDeleted": False, "IsPinned": False, "IsVIP": -1, "LeadType": -1}]),
    "products": ("/product/search", [{"Keywords": ""}]),
    "deals": ("/deal/search_v2", [{}]),
    "cases": ("/Case/search", [{}]),
    "activities": ("/activity/search", [dict(WIDE), {**WIDE, "IsDone": True}, {**WIDE, "IsDone": False}]),
}
DETAILS = {
    "persons": "/contact/GetContactDetail", "companies": "/contact/GetContactDetail",
    "deals": "/deal/getdealdetail", "cases": "/case/GetCaseDetail",
}
CONFIG = {
    "users": ("/User/List", {"IgnoreDisabledUsers": False, "IgnoreInvitationPendingUsers": False}),
    "deal_pipelines": ("/pipeline/list/0", {}), "case_pipelines": ("/pipeline/list/1", {}),
    "lost_reasons": ("/Deal/GetLostReasons", {}), "deal_labels": ("/Label/GetDealLabels", None),
    "case_labels": ("/Label/GetCaseLabels", None), "activity_types": ("/activity/GetActivityType", {}),
    "custom_fields": ("/customfield/GetCustomfieldList", {}), "sources": ("/Source/GetList", {}),
    "tags": ("/Tag/GetTagList", {}), "segments": ("/Segment/GetList", {"ParentId": ZERO}),
    "product_categories": ("/product/categories", {}), "bank_accounts": ("/payment/GetBankAccounts", {}),
    "gateways": ("/payment/GetGateways", {}),
}
EXTRA = {"payments": ("/payment/Search", [{}])}
