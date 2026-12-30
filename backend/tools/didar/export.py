"""مرحله ۲: اکسپورت کامل دیدار (خام، بدون حذف هیچ فیلدی).

    python backend/tools/didar/export.py --out didar_export

اگر قطع شد دوباره همان دستور را بزنید؛ جزئیاتی که گرفته شده دوباره گرفته نمی‌شود.
"""
import argparse
import json
import re
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from client import CONFIG, DETAILS, EXTRA, SEARCHES, WIDE, Didar, DidarError, record_id, rows_of  # noqa: E402


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            out.append(json.loads(line))
        except ValueError:  # خط نیمه‌کاره از اجرای قبلی
            pass
    return out


def write_jsonl(path: Path, rows):
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    tmp.replace(path)


def fetch_all(api: Didar, path: str, criteria: dict, page: int, found: dict, label: str):
    start = 0
    total = None
    while True:
        rows, t = rows_of(api.call(path, {"Criteria": criteria, "From": start, "Limit": page}))
        total = t if t is not None else total
        before = len(found)
        for r in rows:
            found[record_id(r) or json.dumps(r, sort_keys=True)] = r
        start += len(rows)
        print(f"\r{label}: {len(found)}" + (f"/{total}" if total is not None else ""), end="", flush=True)
        # صفحه خالی یا بدون رکورد تازه یعنی پایان (سرور ممکن است Limit را کوچک‌تر کند)
        if not rows or len(found) == before or (total is not None and start >= int(total)):
            break
    return total


def download_files(out: Path):
    """پیوست‌ها: هر آدرس فایل روی دامنه دیدار که در داده‌ها باشد. کلید API همراه آن فرستاده نمی‌شود."""
    urls = set()
    for f in out.glob("*.jsonl"):
        urls.update(re.findall(r'https://[\w.-]*didar\.me/[^"\\ ]+\.\w{2,5}', f.read_text(encoding="utf-8")))
    folder = out / "files"
    failed = []
    for i, url in enumerate(sorted(urls), 1):
        target = folder / urllib.parse.unquote(urllib.parse.urlparse(url).path).lstrip("/").replace("..", "_")
        if target.exists():
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            with urllib.request.urlopen(urllib.parse.quote(url, safe=":/?&=%"), timeout=60) as r:
                target.write_bytes(r.read())
        except Exception as e:  # noqa: BLE001
            failed.append(f"{url}\t{e}")
        print(f"\rfiles: {i}/{len(urls)}", end="", flush=True)
    if failed:
        (out / "files_failed.txt").write_text("\n".join(failed), encoding="utf-8")
    return {"found": len(urls), "failed": len(failed)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="didar_export")
    ap.add_argument("--page", type=int, default=100)
    ap.add_argument("--delay", type=float, default=0.25)
    ap.add_argument("--no-contact-details", action="store_true", help="سریع‌تر؛ فقط ردیف‌های فهرست اشخاص")
    ap.add_argument("--per-record-activities", action="store_true",
                    help="فعالیت‌های تک‌تک معاملات و کارت‌ها را هم بگیر (کندتر، برای وقتی که تعداد فعالیت کم آمد)")
    args = ap.parse_args()
    api, out = Didar(args.delay), Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    manifest = {"started": datetime.now(timezone.utc).isoformat(), "counts": {}, "expected": {}, "errors": []}

    for name, (path, payload) in CONFIG.items():
        try:
            rows, _ = rows_of(api.call(path, payload))
            write_jsonl(out / f"{name}.jsonl", rows)
            manifest["counts"][name] = len(rows)
        except DidarError as e:
            manifest["errors"].append(f"{name}: {e}")

    for name, (path, variants) in {**SEARCHES, **EXTRA}.items():
        found, totals = {}, []
        for criteria in variants:
            try:
                totals.append(fetch_all(api, path, criteria, args.page, found, name))
                if totals[-1] is not None and len(found) >= totals[-1]:
                    break  # همه گرفته شد؛ حالت‌های دیگر جست‌وجو لازم نیست
            except DidarError as e:
                manifest["errors"].append(f"{name} {criteria.get('IsDone', '')}: {e}")
        print()
        if not totals:
            continue
        write_jsonl(out / f"{name}.jsonl", found.values())
        manifest["counts"][name] = len(found)
        known = [int(t) for t in totals if t is not None]
        if known:
            manifest["expected"][name] = max(known)

    for name, path in DETAILS.items():
        if args.no_contact_details and path == "/contact/GetContactDetail":
            continue
        rows = read_jsonl(out / f"{name}.jsonl")
        target = out / f"{name}_detail.jsonl"
        done = {r["_id"] for r in read_jsonl(target)}
        if target.exists():  # خط نیمه‌کاره حذف شود
            write_jsonl(target, read_jsonl(target))
        with target.open("a", encoding="utf-8") as f:
            for i, r in enumerate(rows, 1):
                rid = record_id(r)
                if not rid or rid in done:
                    continue
                try:
                    d = api.call(path, {"Id": rid})
                    f.write(json.dumps({"_id": rid, "detail": d}, ensure_ascii=False) + "\n")
                    f.flush()
                except DidarError as e:
                    manifest["errors"].append(f"{name} {rid}: {e}")
                print(f"\r{name} detail: {i}/{len(rows)}", end="", flush=True)
        print()

    if args.per_record_activities:
        found = {record_id(r): r for r in read_jsonl(out / "activities.jsonl")}
        for name, key in (("deals", "DealId"), ("cases", "CaseId")):
            rows = read_jsonl(out / f"{name}.jsonl")
            for i, r in enumerate(rows, 1):
                try:
                    fetch_all(api, "/activity/search", {**WIDE, key: record_id(r)}, args.page, found, f"activities ({name} {i}/{len(rows)})")
                except DidarError as e:
                    manifest["errors"].append(f"activities {key}={record_id(r)}: {e}")
            print()
        write_jsonl(out / "activities.jsonl", found.values())
        manifest["counts"]["activities"] = len(found)

    manifest["files"] = download_files(out)
    print()
    manifest["finished"] = datetime.now(timezone.utc).isoformat()
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(manifest["counts"], ensure_ascii=False, indent=2))
    for name, exp in manifest["expected"].items():
        if manifest["counts"].get(name, 0) < exp:
            print(f"⚠ {name}: دیدار {exp} رکورد گزارش می‌دهد ولی {manifest['counts'].get(name, 0)} گرفته شد")
    if manifest["errors"]:
        print(f"⚠ {len(manifest['errors'])} خطا؛ در manifest.json ببینید و دوباره اجرا کنید")


if __name__ == "__main__":
    main()
