"""مرحله ۱: چه چیزهایی از دیدار قابل استخراج است؟

    python backend/tools/didar/discover.py

خروجی didar_discovery.md فقط نام فیلدها، نوع، درصد پر بودن و تعداد رکوردهاست (بدون داده مشتری).
"""
import argparse
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from client import CONFIG, DETAILS, EXTRA, SEARCHES, ZERO, Didar, DidarError, record_id, rows_of  # noqa: E402


def walk(value, path, out):
    if isinstance(value, dict):
        for k, v in value.items():
            walk(v, f"{path}.{k}" if path else k, out)
    elif isinstance(value, list):
        out[path].append("list" if value else None)
        for v in value[:20]:
            walk(v, path + "[]", out)
    else:
        empty = value in (None, "", ZERO)
        out[path].append(None if empty else type(value).__name__)


def schema(records: list) -> list[str]:
    seen = defaultdict(list)
    for r in records:
        walk(r, "", seen)
    lines = ["| فیلد | نوع | پر |", "|---|---|---|"]
    for path, vals in sorted(seen.items()):
        filled = [v for v in vals if v]
        lines.append(f"| `{path or '(value)'}` | {'/'.join(sorted(set(filled))) or '-'} | {100 * len(filled) // len(vals)}% |")
    return lines


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sample", type=int, default=30, help="تعداد نمونه برای هر موجودیت")
    ap.add_argument("--out", default="didar_discovery.md")
    args = ap.parse_args()
    api = Didar()
    summary, body = [], []

    for name, (path, payload) in CONFIG.items():
        try:
            rows, _ = rows_of(api.call(path, payload))
        except DidarError as e:
            summary.append(f"| {name} | `{path}` | ❌ {str(e)[:120]} |")
            continue
        summary.append(f"| {name} | `{path}` | ✅ {len(rows)} |")
        body += [f"\n## {name}", *schema(rows[:200])]
        if name != "users":  # نام تنظیمات کمک می‌کند؛ نام کاربران نه
            titles = [str(r.get("Title") or r.get("Name")) for r in rows if isinstance(r, dict) and (r.get("Title") or r.get("Name"))]
            if titles:
                body.append("\nعنوان‌ها: " + "، ".join(titles[:60]))
        print(name, len(rows))

    for name, (path, variants) in {**SEARCHES, **EXTRA}.items():
        sample, totals = {}, []
        for criteria in variants:
            try:
                rows, total = rows_of(api.call(path, {"Criteria": criteria, "From": 0, "Limit": args.sample}))
            except DidarError as e:
                totals.append(f"❌ {str(e)[:100]}")
                continue
            flags = {k: v for k, v in criteria.items() if k == "IsDone"}
            totals.append(f"✅ TotalCount={total} {flags or ''} (دریافتی {len(rows)})")
            sample.update({record_id(r) or str(i): r for i, r in enumerate(rows) if isinstance(r, dict)})
        summary.append(f"| {name} | `{path}` | {'؛ '.join(totals)} |")
        records = list(sample.values())
        body += [f"\n## {name} (نتیجه جست‌وجو)", *schema(records)]
        print(name, totals)
        if name == "activities":
            notes = sum(1 for r in records if (r.get("ActivityTypeId") or ZERO) == ZERO)
            body.append(f"\nیادداشت در نمونه (نوع صفر): {notes} از {len(records)}")
        if name in DETAILS:
            details = []
            for r in records[: args.sample]:
                try:
                    d = api.call(DETAILS[name], {"Id": record_id(r)})
                    if isinstance(d, dict):
                        details.append(d)
                except DidarError as e:
                    summary.append(f"| {name} detail | `{DETAILS[name]}` | ❌ {str(e)[:120]} |")
                    break
            if details:
                summary.append(f"| {name} detail | `{DETAILS[name]}` | ✅ |")
                body += [f"\n## {name} (جزئیات یک رکورد)", *schema(details)]

    Path(args.out).write_text("\n".join(["# کشف داده‌های دیدار", "", "| بخش | مسیر | نتیجه |", "|---|---|---|", *summary, *body]) + "\n", encoding="utf-8")
    print("گزارش:", args.out)


if __name__ == "__main__":
    main()
