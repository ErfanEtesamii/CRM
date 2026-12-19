"""Accounting connection (Didar «اتصال به حسابداری»): Hesabfa over its web-service API (contact/save, invoice/save), and
a Sepidar import workbook for on-premise Sepidar. With «ارسال خودکار» on, every issued invoice is pushed by the event
subscriber; each push is recorded once (accounting_pushes), so a retry never duplicates a document."""
import io
import logging

import httpx
from sqlalchemy import select

from app.core.base import utcnow
from app.core.context import current_tenant_id
from app.core.events import subscribe
from app.core.secrets import decrypt_json, encrypt_json
from app.modules.acquisition.models import AccountingPush
from app.modules.identity.service import Conflict
from app.modules.integrations import settings as modset
from app.shared import jalali

log = logging.getLogger(__name__)
DEFAULTS = {"provider": "none", "auto_push": False, "secret_enc": "", "api_url": "https://api.hesabfa.com/v1", "last_test": None}
modset.DEFAULTS.setdefault("accounting", DEFAULTS)
HTTP = None            # tests: async fn(url, body) -> dict


async def get_cfg(session) -> dict:
    return await modset.get(session, "accounting")


def public(cfg: dict) -> dict:
    sec = decrypt_json(cfg.get("secret_enc")) if cfg.get("secret_enc") else {}
    return {"provider": cfg["provider"], "auto_push": cfg["auto_push"], "api_url": cfg["api_url"], "has_key": bool(sec.get("api_key")),
            "has_token": bool(sec.get("login_token")), "last_test": cfg.get("last_test")}


async def save(session, body: dict) -> dict:
    vals = {k: body[k] for k in ("provider", "auto_push", "api_url") if k in body and body[k] is not None}
    if vals.get("provider", "none") not in ("none", "hesabfa", "sepidar"):
        raise Conflict("نرم‌افزار حسابداری نامعتبر است")
    if body.get("api_key") or body.get("login_token"):
        old = decrypt_json((await get_cfg(session)).get("secret_enc")) if (await get_cfg(session)).get("secret_enc") else {}
        vals["secret_enc"] = encrypt_json({**old, **{k: body[k] for k in ("api_key", "login_token") if body.get(k)}})
    return public(await modset.put(session, "accounting", vals))


async def _call(cfg: dict, method: str, payload: dict) -> dict:
    sec = decrypt_json(cfg.get("secret_enc")) if cfg.get("secret_enc") else {}
    if not sec.get("api_key") or not sec.get("login_token"):
        raise Conflict("کلید API و توکن ورود حسابفا را در تنظیمات وارد کنید")
    body = {"apiKey": sec["api_key"], "loginToken": sec["login_token"], **payload}
    url = f"{cfg['api_url'].rstrip('/')}/{method}"
    try:
        if HTTP is not None:
            data = await HTTP(url, body)
        else:
            async with httpx.AsyncClient(timeout=30) as c:
                r = await c.post(url, json=body)
                data = r.json()
    except (httpx.HTTPError, ValueError) as e:
        raise Conflict("ارتباط با حسابفا برقرار نشد") from e
    if not data.get("Success"):
        raise Conflict(f"حسابفا: {data.get('ErrorMessage') or data.get('ErrorCode') or 'خطای نامشخص'}")
    return data.get("Result") or {}


def _contact_payload(inv) -> tuple[str, dict]:
    b = inv.buyer or {}
    code = (b.get("mobile") or str(inv.person_id or inv.company_id or inv.id))[-20:]
    return code, {"Code": code, "Name": b.get("name") or "مشتری", "ContactType": 2 if inv.company_id else 1,
                  "Mobile": b.get("mobile") or "", "Address": b.get("address") or "", "NationalCode": b.get("national_id") or "",
                  "EconomicCode": b.get("economic_code") or "", "NodeFamily": "اشخاص :‌ مشتریان"}


def invoice_payload(inv, contact_code: str) -> dict:
    items = []
    for i, ln in enumerate(inv.lines or [], start=1):
        qty = float(ln.get("qty") or 1)
        unit = int(ln.get("unit_price") or 0)
        gross = int(round(unit * qty))
        items.append({"RowNumber": i, "ItemCode": ln.get("code") or "", "Description": ln.get("title") or "", "Quantity": qty,
                      "UnitPrice": unit, "Discount": max(0, gross - int(ln.get("net") or gross)), "Tax": int(ln.get("tax") or 0)})
    return {"Number": inv.number, "InvoiceType": 0, "ContactCode": contact_code, "Date": inv.issue_date.isoformat(),
            "DueDate": inv.issue_date.isoformat(), "Reference": str(inv.item_id or ""), "Status": 1, "Freight": int(inv.shipping or 0),
            "Note": (inv.notes or "")[:400], "InvoiceItems": items}


async def push_invoice(session, invoice_id, force: bool = False) -> AccountingPush:
    from app.modules.billing.models import Invoice
    cfg = await get_cfg(session)
    if cfg["provider"] != "hesabfa":
        raise Conflict("ارسال مستقیم فقط برای حسابفا است؛ برای سپیدار فایل خروجی بگیرید")
    inv = await session.get(Invoice, invoice_id)
    if inv is None or inv.tenant_id != current_tenant_id():
        raise Conflict("فاکتور پیدا نشد")
    if inv.status in ("draft", "pending_approval", "void"):
        raise Conflict("فقط فاکتور صادرشده به حسابداری می‌رود")
    rec = (await session.execute(select(AccountingPush).where(AccountingPush.tenant_id == current_tenant_id(), AccountingPush.provider == "hesabfa",
                                                              AccountingPush.entity == "invoice", AccountingPush.entity_id == inv.id))).scalar_one_or_none()
    if rec is not None and rec.ok and not force:
        return rec
    if rec is None:
        rec = AccountingPush(provider="hesabfa", entity="invoice", entity_id=inv.id)
        session.add(rec)
    try:
        code, contact = _contact_payload(inv)
        await _call(cfg, "contact/save", {"contact": contact})
        res = await _call(cfg, "invoice/save", {"invoice": invoice_payload(inv, code)})
        rec.ok, rec.error, rec.remote_ref = True, None, str(res.get("Number") or res.get("Id") or inv.number)
    except Conflict as e:
        rec.ok, rec.error = False, str(e)
    rec.at = utcnow()
    await session.flush()
    return rec


async def test(session) -> dict:
    cfg = await get_cfg(session)
    if cfg["provider"] != "hesabfa":
        raise Conflict("ابتدا حسابفا را انتخاب کنید")
    ok, msg = True, "اتصال برقرار است"
    try:
        await _call(cfg, "contact/getcontacts", {"queryInfo": {"Take": 1}})
    except Conflict as e:
        ok, msg = False, str(e)
    await modset.put(session, "accounting", {"last_test": {"ok": ok, "message": msg, "at": utcnow().isoformat()}})
    return {"ok": ok, "message": msg}


SEPIDAR_HEADERS = ["شماره فاکتور", "تاریخ", "کد طرف حساب", "نام طرف حساب", "کد ملی/شناسه", "کد کالا", "شرح کالا", "تعداد",
                   "واحد", "فی (ریال)", "تخفیف (ریال)", "مالیات و عوارض (ریال)", "مبلغ کل (ریال)"]


async def sepidar_workbook(session, start=None, end=None) -> bytes:
    """Invoice lines in the column order of Sepidar's «ورود اطلاعات فاکتور فروش از اکسل»."""
    from openpyxl import Workbook
    from app.modules.billing.models import Invoice
    q = select(Invoice).where(Invoice.tenant_id == current_tenant_id(), Invoice.status.in_(("issued", "partially_paid", "paid")))
    if start:
        q = q.where(Invoice.issue_date >= start)
    if end:
        q = q.where(Invoice.issue_date <= end)
    wb = Workbook()
    ws = wb.active
    ws.title = "فاکتور فروش"
    ws.sheet_view.rightToLeft = True
    ws.append(SEPIDAR_HEADERS)
    for inv in (await session.execute(q.order_by(Invoice.issue_date, Invoice.number))).scalars():
        code, _ = _contact_payload(inv)
        b = inv.buyer or {}
        for ln in inv.lines or []:
            qty = float(ln.get("qty") or 1)
            unit = int(ln.get("unit_price") or 0)
            gross = int(round(unit * qty))
            ws.append([inv.number, jalali.format_jalali_date(inv.issue_date, False), code, b.get("name") or "", b.get("national_id") or "",
                       ln.get("code") or "", ln.get("title") or "", qty, ln.get("unit") or "", unit, max(0, gross - int(ln.get("net") or gross)),
                       int(ln.get("tax") or 0), int(ln.get("total") or 0)])
    for col, w in zip("ABCDEFGHIJKLM", (14, 12, 16, 24, 14, 12, 34, 8, 8, 14, 14, 16, 16)):
        ws.column_dimensions[col].width = w
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


@subscribe("invoice.issued")
async def _auto_push(session, evt):
    cfg = await get_cfg(session)
    if cfg["provider"] != "hesabfa" or not cfg.get("auto_push"):
        return
    try:
        await push_invoice(session, evt.entity_id)
    except Conflict as e:          # recorded on the push row; never breaks invoicing
        log.warning("accounting push skipped: %s", e)
