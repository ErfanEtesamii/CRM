"""افزودن محصولات از CSV فروشگاه به Faraz CRM. از پوشه backend اجرا شود.

    python -m tools.import_products C:\\EtesamiBot\\products.csv            # آزمایشی، چیزی ذخیره نمی‌شود
    python -m tools.import_products C:\\EtesamiBot\\products.csv --apply

نام محصول = ستون «اسم حسابداری»، قیمت = ستون «قیمت اصلی» (تومان؛ در دیتابیس ریال ذخیره می‌شود).
محصول هم‌نام موجود به‌روزرسانی می‌شود و تکراری ساخته نمی‌شود. چیزی حذف نمی‌شود.
"""
import argparse
import asyncio
import csv
import hashlib
import re
from pathlib import Path

from sqlalchemy import select

from app.core.context import Actor, set_actor
from app.core.db import sessionmaker
from app.models import load_all  # noqa: F401
from app.modules.billing.models import Product
from app.modules.billing.service import product_search_text
from app.shared.search import normalize_fa, normalize_fa_display

CATALOG = Path(__file__).resolve().parents[1] / "ordersync" / "data" / "didar_product_catalog.xlsx"
NAME, PRICE, CODE, WOO = "اسم حسابداری", "قیمت اصلی", "کد پارسیان", "وردپرس"


def key(s) -> str:
    return " ".join(normalize_fa(str(s or "")).replace("\u200c", " ").split())


def loose(s) -> str:
    """نام بدون ارتفاع «(h=13)»؛ کاتالوگ دیدار معمولاً آن را ندارد."""
    return " ".join(re.sub(r"\(\s*h\s*=\s*[\d.]+\s*\)", "", key(s), flags=re.I).split())


def number(s) -> int:
    s = normalize_fa(s or "").replace(",", "").replace("٬", "").strip()
    return int(float(s)) if re.fullmatch(r"\d+(\.\d+)?", s) else 0


def read_rows(path: str) -> list[dict]:
    with open(path, encoding="utf-8-sig", newline="") as f:
        table = list(csv.reader(f))
    head = [" ".join(h.split()) for h in table[0]]
    missing = [c for c in (NAME, PRICE, CODE, WOO) if c not in head]
    if missing:
        raise SystemExit(f"ستون پیدا نشد: {missing}")
    return [{c: r[head.index(c)].strip() for c in (NAME, PRICE, CODE, WOO)} for r in table[1:]]


def catalog_codes() -> dict[str, set[str]]:
    """نام -> کد دیدار، تا سفارش‌هایی که ordersync می‌فرستد به همین محصول بخورند."""
    from openpyxl import load_workbook
    out: dict[str, set[str]] = {}
    if not CATALOG.exists():
        return out
    rows = load_workbook(CATALOG, read_only=True).worksheets[0].iter_rows(values_only=True)
    head = list(next(rows))
    t, c = head.index("عنوان محصول"), head.index("کد محصول")
    for r in rows:
        if r[t] and r[c] not in (None, ""):
            code = str(int(r[c])) if isinstance(r[c], float) else str(r[c]).strip()
            out.setdefault(loose(r[t]), set()).add(code)
    return out


async def run(args):
    rows = read_rows(args.file)
    catalog = catalog_codes()
    reserved = {code for codes in catalog.values() for code in codes}
    factor = 10 if args.unit == "toman" else 1
    items: dict[str, dict] = {}
    nameless, conflicts = [], []
    for i, r in enumerate(rows, 2):
        title = (normalize_fa_display(r[NAME]) or "")[:300]
        if not title:
            nameless.append(i)
            continue
        item = items.setdefault(key(title), {"title": title, "price": 0, "code": "", "woo": ""})
        price = number(r[PRICE]) * factor
        if item["price"] and price and price != item["price"]:
            conflicts.append(title)
        item["price"] = item["price"] or price
        item["code"] = item["code"] or r[CODE]
        item["woo"] = item["woo"] or (r[WOO] if r[WOO].isdigit() else "")

    set_actor(Actor(type="system", name="ورود محصولات سایت"))
    created = updated = unchanged = 0
    async with sessionmaker()() as s:
        existing = list((await s.execute(select(Product))).scalars())
        by_title, by_code = {key(p.title): p for p in existing}, {p.code: p for p in existing}
        used = set(by_code)
        matched = set()

        def new_code(k: str, parsian: str) -> str:
            own = catalog.get(loose(k), set())
            for code in sorted(own):
                if code not in used:
                    return code
            if parsian:
                for n in range(1, 100):
                    code = parsian if n == 1 else f"{parsian}-{n}"
                    if code not in used and (code not in reserved or code in own):
                        return code
            return "FH-" + hashlib.sha1(k.encode()).hexdigest()[:10]

        for k, item in items.items():
            p = by_title.get(k) or next((by_code[c] for c in catalog.get(k, ()) if c in by_code), None)
            if p is not None and p.id not in matched:
                matched.add(p.id)
                new = (item["title"], item["price"] or p.price)
                if new == (p.title, p.price):
                    unchanged += 1
                    continue
                p.title, p.price = new
                updated += 1
            else:
                code = new_code(k, item["code"])
                used.add(code)
                p = Product(code=code, title=item["title"], price=item["price"],
                            marketplace_codes={"woo": item["woo"]} if item["woo"] else {})
                s.add(p)
                created += 1
            p.search_text = product_search_text(p)
        others = len(existing) - len(matched)
        if args.apply:
            await s.commit()
        else:
            await s.rollback()

    no_price = [v["title"] for v in items.values() if not v["price"]]
    print(f"ردیف فایل: {len(rows)} | محصول یکتا: {len(items)}")
    print(f"جدید: {created} | به‌روزرسانی: {updated} | بدون تغییر: {unchanged}")
    print(f"محصولات موجود در CRM که در فایل نیستند (دست‌نخورده): {others}")
    print(f"ردیف بدون اسم حسابداری (رد شد): {nameless}")
    print(f"هم‌نام با قیمت متفاوت: {conflicts}")
    print(f"بدون قیمت ({len(no_price)}):")
    for t in no_price:
        print("  -", t)
    print("\nذخیره شد" if args.apply else "\nاجرای آزمایشی؛ چیزی ذخیره نشد")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("file")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--unit", choices=("toman", "rial"), default="toman", help="واحد قیمت در فایل")
    asyncio.run(run(ap.parse_args()))


if __name__ == "__main__":
    main()
