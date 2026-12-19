"""RTL PDF / HTML rendering of proformas and invoices (SPEC 6.3.8): Persian digits, Jalali dates,
amounts in words. The same HTML feeds the editor preview and WeasyPrint, so what staff see is
what is printed. The PDF is cached by a hash of everything that influences it."""
import base64
from html import escape
import hashlib
import json
from pathlib import Path

from app.core.context import current_tenant_id
from app.modules.billing.models import BillingSettings
from app.shared import jalali
from app.shared.numwords import amount_in_words
from app.shared.storage import storage

FONT_DIR = Path(__file__).resolve().parent.parent.parent / "assets" / "fonts"

PLACEHOLDERS = {
    "doc_title": "عنوان سند (پیش‌فاکتور / فاکتور)", "number": "شماره", "version": "نسخه", "issue_date": "تاریخ صدور",
    "valid_until": "اعتبار تا", "seller_name": "نام فروشنده", "seller_economic_code": "کد اقتصادی فروشنده",
    "seller_national_id": "شناسه ملی فروشنده", "seller_address": "نشانی فروشنده", "seller_phone": "تلفن فروشنده",
    "seller_postal_code": "کد پستی فروشنده", "buyer_name": "نام خریدار", "buyer_mobile": "موبایل خریدار",
    "buyer_address": "نشانی خریدار", "buyer_economic_code": "کد اقتصادی خریدار", "lines_table": "جدول اقلام",
    "subtotal": "جمع اقلام", "discount_total": "جمع تخفیف", "tax_total": "مالیات", "shipping": "هزینه ارسال",
    "total": "مبلغ قابل پرداخت", "total_words": "مبلغ به حروف", "notes": "توضیحات", "terms": "شرایط",
    "logo": "لوگو", "stamp": "مهر و امضا", "status": "وضعیت",
}

DEFAULT_TEMPLATE = """<div class="doc">
<table class="head"><tr><td class="logo">{{logo}}</td>
<td class="title"><h1>{{doc_title}}</h1><div>شماره: {{number}}{{version}}</div><div>تاریخ: {{issue_date}}</div>{{valid_until}}</td>
<td class="seller"><b>{{seller_name}}</b><div>کد اقتصادی: {{seller_economic_code}}</div><div>شناسه ملی: {{seller_national_id}}</div>
<div>{{seller_address}}</div><div>کد پستی: {{seller_postal_code}} · تلفن: {{seller_phone}}</div></td></tr></table>
<div class="box"><b>خریدار:</b> {{buyer_name}} <span class="sp">موبایل: {{buyer_mobile}}</span>
<div>{{buyer_address}}</div></div>
{{lines_table}}
<table class="sum">
<tr><td>جمع اقلام</td><td class="n">{{subtotal}}</td></tr>
<tr><td>تخفیف</td><td class="n">{{discount_total}}</td></tr>
<tr><td>مالیات</td><td class="n">{{tax_total}}</td></tr>
<tr><td>هزینه ارسال</td><td class="n">{{shipping}}</td></tr>
<tr class="grand"><td>مبلغ قابل پرداخت (ریال)</td><td class="n">{{total}}</td></tr></table>
<div class="words">به حروف: {{total_words}}</div>
<div class="notes">{{notes}}</div><div class="terms">{{terms}}</div>
<div class="stamp">{{stamp}}</div></div>"""


_FONT_CACHE: dict[str, str] = {}


def _font_src(name: str, browser: bool) -> str:
    """WeasyPrint reads fonts from disk; a browser preview cannot load file:// URLs, so it gets a data URI."""
    if not browser:
        return f"file://{FONT_DIR}/{name}"
    if name not in _FONT_CACHE:
        import base64, os
        path = os.path.join(str(FONT_DIR), name)
        try:
            with open(path, "rb") as f:
                _FONT_CACHE[name] = "data:font/woff2;base64," + base64.b64encode(f.read()).decode()
        except OSError:
            _FONT_CACHE[name] = ""
    return _FONT_CACHE[name]


def _css(paper: str, browser: bool = False) -> str:
    a, l = _font_src("vazirmatn-arabic-wght-normal.woff2", browser), _font_src("vazirmatn-latin-wght-normal.woff2", browser)
    return f"""
@font-face {{ font-family: VazirA; src: url('{a}'); font-weight: 100 900; }}
@font-face {{ font-family: VazirL; src: url('{l}'); font-weight: 100 900; }}
@page {{ size: {paper}; margin: 12mm; }}
html {{ direction: rtl; }}
body {{ font-family: VazirA, VazirL, sans-serif; font-size: 10.5pt; color: #111; direction: rtl; text-align: right; }}
h1 {{ font-size: 18pt; margin: 0 0 4px; }}
table {{ width: 100%; border-collapse: collapse; }}
.head td {{ vertical-align: top; width: 33%; }} .head .title {{ text-align: center; }}
.head .seller {{ font-size: 9pt; }} .head .logo img {{ max-height: 60px; }}
.box {{ border: 1px solid #999; padding: 6px 8px; margin: 8px 0; }} .sp {{ margin-right: 18px; }}
table.lines th, table.lines td {{ border: 1px solid #888; padding: 4px 5px; font-size: 9.5pt; }}
table.lines th {{ background: #eee; }} td.n {{ text-align: left; direction: ltr; white-space: nowrap; }}
table.sum {{ width: 55%; margin-right: 0; margin-left: auto; margin-top: 8px; }}
table.sum td {{ border: 1px solid #888; padding: 4px 6px; }} tr.grand td {{ font-weight: 700; background: #f3f3f3; }}
.words {{ margin-top: 8px; font-weight: 700; }} .notes, .terms {{ margin-top: 8px; font-size: 9pt; white-space: pre-wrap; }}
.stamp img {{ max-height: 90px; }} .badge {{ border: 2px solid #b91c1c; color: #b91c1c; padding: 2px 10px; display: inline-block; }}
"""


def money(n) -> str:
    return jalali.fa_digits(f"{int(n or 0):,}").replace(",", "٬")


def _img(key: str | None) -> str:
    if not key:
        return ""
    try:
        data = storage().get(key)
    except Exception:  # noqa: BLE001
        return ""
    mime = "image/png" if data[:4] == b"\x89PNG" else "image/jpeg"
    return f'<img src="data:{mime};base64,{base64.b64encode(data).decode()}">'


def _lines_table(doc) -> str:
    rows = []
    for i, ln in enumerate(doc.lines or [], 1):
        qty = ln["qty"]
        qtxt = jalali.fa_digits(int(qty) if float(qty).is_integer() else qty)
        disc = (f"{jalali.fa_digits(ln['discount_value'])}٪" if ln["discount_type"] == "percent" and ln["discount_value"]
                else money(ln["discount_value"]) if ln["discount_value"] else "—")
        rows.append(f"<tr><td>{jalali.fa_digits(i)}</td><td>{escape(ln.get('code') or '')}</td>"
                    f"<td>{escape(ln['title'])}</td><td>{escape(ln.get('unit') or '')}</td><td>{qtxt}</td>"
                    f"<td class='n'>{money(ln['unit_price'])}</td><td>{disc}</td>"
                    f"<td class='n'>{money(ln['net'])}</td><td class='n'>{money(ln['tax'])}</td>"
                    f"<td class='n'>{money(ln['total'])}</td></tr>")
    head = ("<tr><th>ردیف</th><th>کد</th><th>شرح کالا</th><th>واحد</th><th>تعداد</th><th>قیمت واحد</th>"
            "<th>تخفیف</th><th>مبلغ پس از تخفیف</th><th>مالیات</th><th>جمع</th></tr>")
    return f"<table class='lines'>{head}{''.join(rows)}</table>"


def context(doc, st: BillingSettings, kind: str) -> dict:
    b = doc.buyer or {}
    version = f"، نسخه {jalali.fa_digits(doc.version)}" if kind == "quote" and doc.version > 1 else ""
    unit = "ریال" if doc.currency in (None, "IRR") else "ریال"
    status = ""
    if doc.status == "void":
        status = '<div class="badge">باطل شده</div>'
    num = doc.number.replace("Q-", "Q-")
    return {
        "doc_title": "پیش‌فاکتور" if kind == "quote" else "فاکتور فروش", "number": jalali.fa_digits(num) if not num.startswith("Q-")
        else "Q-" + jalali.fa_digits(num[2:]), "version": version,
        "issue_date": jalali.format_jalali_date(doc.issue_date),
        "valid_until": (f"<div>اعتبار تا: {jalali.format_jalali_date(doc.valid_until)}</div>"
                        if kind == "quote" and doc.valid_until else ""),
        "seller_name": escape(st.seller_name), "seller_economic_code": jalali.fa_digits(st.economic_code or "—"),
        "seller_national_id": jalali.fa_digits(st.national_id or "—"),
        "seller_address": escape(" ، ".join(x for x in (st.province, st.city, st.address) if x)),
        "seller_phone": jalali.fa_digits(st.phone or "—"), "seller_postal_code": jalali.fa_digits(st.postal_code or "—"),
        "buyer_name": escape(b.get("name") or "—"), "buyer_mobile": jalali.fa_digits(b.get("mobile") or "—"),
        "buyer_address": escape(b.get("address") or ""), "buyer_economic_code": jalali.fa_digits(b.get("economic_code") or ""),
        "lines_table": _lines_table(doc), "subtotal": money(doc.subtotal), "discount_total": money(doc.discount_total),
        "tax_total": money(doc.tax_total), "shipping": money(doc.shipping), "total": money(doc.total),
        "total_words": amount_in_words(doc.total, unit), "notes": escape(doc.notes or ""),
        "terms": escape(doc.terms or ""), "logo": _img(st.logo_key), "stamp": _img(st.stamp_key), "status": status,
    }


def render_html(doc, st: BillingSettings, kind: str, full: bool = True, browser: bool = False) -> str:
    tpl = st.template_html or DEFAULT_TEMPLATE
    ctx = context(doc, st, kind)
    body = tpl
    for k, v in ctx.items():
        body = body.replace("{{" + k + "}}", v)
    if ctx["status"] and "{{status}}" not in tpl:
        body = ctx["status"] + body
    return (f"<!doctype html><html lang='fa' dir='rtl'><head><meta charset='utf-8'><style>{_css(st.paper, browser)}</style></head>"
            f"<body>{body}</body></html>") if full else body


def _safe_fetcher():
    """Templates can never fetch remote content (SSRF): only data: URIs and our own font files load."""
    from weasyprint.urls import URLFetcher, URLFetchingError

    class SafeFetcher(URLFetcher):
        def fetch(self, url, headers=None):
            if url.startswith("data:") or url.startswith(f"file://{FONT_DIR}"):
                return super().fetch(url, headers)
            raise URLFetchingError("blocked url in document template")
    return SafeFetcher(allowed_protocols={"data", "file"})


def content_hash(doc, st: BillingSettings, kind: str) -> str:
    payload = json.dumps([kind, doc.number, doc.status, doc.version if kind == "quote" else 0, doc.lines, doc.subtotal,
                          doc.total, doc.shipping, doc.doc_discount, str(doc.issue_date), str(getattr(doc, "valid_until", "")),
                          doc.notes, doc.terms, doc.buyer, st.template_html, st.paper, st.seller_name, st.economic_code,
                          st.national_id, st.address, st.phone, st.logo_key, st.stamp_key, st.postal_code],
                         ensure_ascii=False, default=str)
    return hashlib.sha256(payload.encode()).hexdigest()


def render_pdf(doc, st: BillingSettings, kind: str) -> bytes:
    """Cached by content hash: unchanged documents are served from storage."""
    h = content_hash(doc, st, kind)
    key = f"pdf/{current_tenant_id()}/{kind}-{doc.id}-{h[:16]}.pdf"
    if doc.pdf_hash == h and doc.pdf_key and storage().exists(doc.pdf_key):
        return storage().get(doc.pdf_key)
    from weasyprint import HTML
    data = HTML(string=render_html(doc, st, kind), url_fetcher=_safe_fetcher()).write_pdf()
    storage().put(key, data)
    doc.pdf_key, doc.pdf_hash = key, h
    return data
