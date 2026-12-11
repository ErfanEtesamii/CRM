"""Import and export shared by all entities (SPEC 3.4).

Import: upload XLSX/CSV -> header row detection -> column mapping (auto by Persian/English
header names, last mapping remembered) -> options -> dry run (same code path, rolled back,
so its counts equal the real run) -> background run with progress -> error file.
Every created row carries import_job_id so the whole import can be undone.

Export: entity + filter + columns -> background job -> XLSX kept 30 days, audited, and a
security notification when configured.
"""
from collections.abc import Awaitable, Callable
import csv
from dataclasses import dataclass, field
from datetime import timedelta
import io
import logging
import uuid

from openpyxl import Workbook, load_workbook
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import write_audit
from app.core.base import utcnow
from app.core.context import Actor, current_tenant_id, set_actor
from app.core.events import emit
from app.shared.models import ExportJob, ImportJob
from app.shared.search import normalize_fa
from app.shared.storage import storage

log = logging.getLogger("io")
EXPORT_TTL = timedelta(days=30)
SAMPLE_ROWS = 50
CHUNK = 100
MAX_ROWS = 50_000

DEDUPE_KEYS = {"mobile": "موبایل", "email": "ایمیل", "code": "کد"}
ON_MATCH = {"skip": "رد شود", "update_empty": "فقط فیلدهای خالی پر شود", "overwrite": "بازنویسی شود"}


class RowError(Exception):
    pass


@dataclass
class ImportField:
    key: str
    label: str
    aliases: tuple[str, ...] = ()
    required: bool = False


@dataclass
class ImportSpec:
    entity: str
    label: str
    permission: str
    fields: list[ImportField]
    # async (session, values, options, job) -> "new" | "updated" | "skipped"; raise RowError
    process_row: Callable[..., Awaitable[str]]
    # async (session, job) -> number of rows removed
    undo: Callable[..., Awaitable[int]]
    extra_fields: Callable[..., Awaitable[list[ImportField]]] | None = None   # custom fields


@dataclass
class ExportSpec:
    entity: str
    label: str
    permission: str
    columns: dict[str, str]                         # key -> Persian header, in default order
    # async (session, user, filter, columns) -> list[dict]
    fetch: Callable[..., Awaitable[list[dict]]]
    extra_columns: Callable[..., Awaitable[dict[str, str]]] | None = None


IMPORTERS: dict[str, ImportSpec] = {}
EXPORTERS: dict[str, ExportSpec] = {}


def register_importer(s: ImportSpec):
    IMPORTERS[s.entity] = s


def register_exporter(s: ExportSpec):
    EXPORTERS[s.entity] = s


# ---------------- reading files ----------------

def _cell(v) -> str:
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    if hasattr(v, "isoformat"):
        return v.isoformat()[:10]
    return str(v).strip()


def read_table(data: bytes, filename: str) -> list[list[str]]:
    name = filename.lower()
    if name.endswith((".xlsx", ".xlsm")):
        wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        ws = wb.worksheets[0]
        rows = [[_cell(c) for c in r] for r in ws.iter_rows(values_only=True)]
        wb.close()
    elif name.endswith((".csv", ".txt")):
        text = None
        for enc in ("utf-8-sig", "cp1256"):
            try:
                text = data.decode(enc)
                break
            except UnicodeDecodeError:
                continue
        if text is None:
            raise RowError("فایل قابل خواندن نیست")
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t") if text.strip() else csv.excel
        rows = [[c.strip() for c in r] for r in csv.reader(io.StringIO(text), dialect)]
    else:
        raise RowError("فقط فایل اکسل (xlsx) یا CSV پذیرفته می‌شود")
    while rows and not any(rows[-1]):
        rows.pop()
    if len(rows) > MAX_ROWS:
        raise RowError(f"حداکثر {MAX_ROWS} ردیف در هر فایل")
    return rows


def _alias_index(fields: list[ImportField]) -> dict[str, str]:
    idx = {}
    for f in fields:
        for a in (f.label, f.key, *f.aliases):
            idx[normalize_fa(a).replace(" ", "")] = f.key
    return idx


def detect_header(rows: list[list[str]], fields: list[ImportField]) -> int:
    """0-based index of the header row: among the first 10 rows, the one matching most
    known header names; otherwise the first non-empty row."""
    idx = _alias_index(fields)
    best, best_score = None, 0
    for i, r in enumerate(rows[:10]):
        score = sum(1 for c in r if normalize_fa(c).replace(" ", "") in idx)
        if score > best_score:
            best, best_score = i, score
    if best is not None:
        return best
    for i, r in enumerate(rows):
        if sum(1 for c in r if c) >= 1:
            return i
    return 0


def suggest_mapping(headers: list[str], fields: list[ImportField], last: dict | None = None) -> dict[str, str]:
    idx = _alias_index(fields)
    valid = {f.key for f in fields}
    out = {}
    last_by_header = {h: k for h, k in (last or {}).items() if k in valid}
    for i, h in enumerate(headers):
        if h in last_by_header:
            out[str(i)] = last_by_header[h]
            continue
        k = idx.get(normalize_fa(h).replace(" ", ""))
        if k and k not in out.values():
            out[str(i)] = k
    return out


async def spec_fields(session, spec: ImportSpec) -> list[ImportField]:
    extra = await spec.extra_fields(session) if spec.extra_fields else []
    return [*spec.fields, *extra]


# ---------------- import jobs ----------------

async def upload(session: AsyncSession, entity: str, filename: str, data: bytes, user_id) -> tuple[ImportJob, dict]:
    spec = IMPORTERS[entity]
    rows = read_table(data, filename)
    if not rows:
        raise RowError("فایل خالی است")
    fields = await spec_fields(session, spec)
    h = detect_header(rows, fields)
    headers = [c or f"ستون {i + 1}" for i, c in enumerate(rows[h])]
    last = (await session.execute(select(ImportJob).where(ImportJob.entity == entity, ImportJob.mapping != {})
                                  .order_by(ImportJob.created_at.desc()).limit(1))).scalar_one_or_none()
    last_by_header = {}
    if last:
        last_by_header = {last.headers[int(i)]: k for i, k in last.mapping.items() if int(i) < len(last.headers)}
    job = ImportJob(entity=entity, filename=filename, header_row=h + 1, headers=headers,
                    total=sum(1 for r in rows[h + 1:] if any(r)), created_by=user_id, file_key="")
    session.add(job)
    await session.flush()
    job.file_key = storage().put(f"imports/{current_tenant_id()}/{job.id}/{_safe(filename)}", data)
    suggestion = suggest_mapping(headers, fields, last_by_header)
    preview = [r for r in rows[h + 1:h + 6]]
    return job, {"suggested_mapping": suggestion, "preview": preview,
                 "fields": [{"key": f.key, "label": f.label, "required": f.required} for f in fields]}


def _safe(name: str) -> str:
    return "".join(c for c in name if c.isalnum() or c in "._-")[-80:] or "file"


def _rows_for(job: ImportJob) -> list[list[str]]:
    rows = read_table(storage().get(job.file_key), job.filename)
    return [r for r in rows[job.header_row:] if any(r)]


def _values(row: list[str], mapping: dict[str, str]) -> dict[str, str]:
    out = {}
    for i, key in mapping.items():
        i = int(i)
        if key and i < len(row) and row[i] != "":
            out[key] = row[i]
    return out


def validate_options(opts: dict) -> dict:
    o = {"dedupe_key": opts.get("dedupe_key") or "mobile", "on_match": opts.get("on_match") or "skip",
         "default_owner_id": opts.get("default_owner_id"), "group_id": opts.get("group_id")}
    if o["dedupe_key"] not in DEDUPE_KEYS or o["on_match"] not in ON_MATCH:
        raise RowError("تنظیمات ورود اطلاعات معتبر نیست")
    return o


async def _process_all(session: AsyncSession, job: ImportJob, rows, on_progress=None):
    spec = IMPORTERS[job.entity]
    fields = {f.key: f for f in await spec_fields(session, spec)}
    required = [f for f in fields.values() if f.required]
    counts = {"new": 0, "updated": 0, "skipped": 0, "errors": 0}
    results = []
    for n, row in enumerate(rows, start=1):
        vals = _values(row, job.mapping)
        try:
            missing = [f.label for f in required if not vals.get(f.key)]
            if missing:
                raise RowError("فیلد الزامی خالی است: " + "، ".join(missing))
            async with session.begin_nested():
                outcome = await spec.process_row(session, vals, job.options, job)
            counts[outcome] += 1
            results.append((row, outcome, ""))
        except RowError as e:
            counts["errors"] += 1
            results.append((row, "error", str(e)))
        except Exception as e:  # noqa: BLE001  one bad row must not stop the file
            log.warning("import row %s failed: %s", n, type(e).__name__)
            counts["errors"] += 1
            results.append((row, "error", "خطای داده در این ردیف"))
        if on_progress and n % CHUNK == 0:
            await on_progress(n, counts)
    return counts, results


OUTCOME_LABELS = {"new": "جدید", "updated": "به‌روزرسانی", "skipped": "رد شد", "error": "خطا"}


async def dry_run(session: AsyncSession, job: ImportJob, mapping: dict, options: dict) -> dict:
    """Runs the real row code inside a transaction that is rolled back."""
    job.mapping, job.options = {str(k): v for k, v in mapping.items() if v}, validate_options(options)
    job_id = job.id
    snapshot = (dict(job.mapping), dict(job.options))
    await session.commit()
    rows = _rows_for(job)
    counts, results = await _process_all(session, job, rows)
    await session.rollback()
    job = await session.get(ImportJob, job_id)
    job.mapping, job.options = snapshot
    job.dry_run_counts = counts
    await session.commit()
    sample = [{"row": r, "outcome": o, "outcome_label": OUTCOME_LABELS[o], "error": e}
              for r, o, e in results[:SAMPLE_ROWS]]
    return {"counts": counts, "sample": sample, "headers": job.headers}


async def run_import(session_factory, job_id) -> dict:
    """Background job. Commits every CHUNK rows so progress is visible."""
    async with session_factory() as session:
        job = await session.get(ImportJob, job_id)
        set_actor(Actor(type="user", id=job.created_by, name=await _user_name(session, job.created_by)))
        job.status, job.processed = "running", 0
        await session.commit()
        rows = _rows_for(job)

        async def progress(n, counts):
            job.processed, job.counts = n, dict(counts)
            await session.commit()

        try:
            counts, results = await _process_all(session, job, rows, progress)
        except Exception as e:  # noqa: BLE001
            await session.rollback()
            job = await session.get(ImportJob, job_id)
            job.status, job.error, job.finished_at = "failed", type(e).__name__, utcnow()
            await session.commit()
            raise
        job.processed, job.counts, job.status, job.finished_at = len(rows), counts, "done", utcnow()
        errors = [(r, e) for r, o, e in results if o == "error"]
        if errors:
            wb = Workbook()
            ws = wb.active
            ws.sheet_view.rightToLeft = True
            ws.append([*job.headers, "دلیل خطا"])
            for r, e in errors:
                ws.append([*r, e])
            buf = io.BytesIO()
            wb.save(buf)
            job.error_file_key = storage().put(f"imports/{current_tenant_id()}/{job.id}/errors.xlsx", buf.getvalue())
        write_audit(session, "import", entity_type=IMPORTERS[job.entity].entity, entity_label_=job.filename,
                    meta={"job_id": str(job.id), "counts": counts})
        emit(session, "import.finished", "import_job", job.id, {"counts": counts, "entity": job.entity})
        await session.commit()
        return counts


async def undo_import(session: AsyncSession, job: ImportJob) -> int:
    if job.status not in ("done", "failed"):
        raise RowError("فقط ورود اطلاعات تمام‌شده قابل برگشت است")
    n = await IMPORTERS[job.entity].undo(session, job)
    job.status = "undone"
    write_audit(session, "delete", entity_type=job.entity, entity_label_=job.filename,
                meta={"undo_import": str(job.id), "removed": n})
    return n


async def _user_name(session, uid):
    if not uid:
        return "سیستم"
    from app.modules.identity.models import User
    u = await session.get(User, uid)
    return u.full_name if u else ""


# ---------------- export ----------------

async def export_columns(session, spec: ExportSpec) -> dict[str, str]:
    cols = dict(spec.columns)
    if spec.extra_columns:
        cols.update(await spec.extra_columns(session))
    return cols


async def create_export(session: AsyncSession, user, entity: str, filter_: dict | None, columns: list[str]) -> ExportJob:
    spec = EXPORTERS[entity]
    valid = await export_columns(session, spec)
    columns = [c for c in (columns or list(spec.columns)) if c in valid]
    if not columns:
        raise RowError("هیچ ستونی انتخاب نشده است")
    job = ExportJob(entity=entity, filter=filter_, columns=columns, created_by=user.id)
    session.add(job)
    await session.flush()
    return job


async def run_export(session_factory, job_id) -> int:
    from sqlalchemy.orm import joinedload
    from app.modules.identity.models import User
    async with session_factory() as session:
        job = await session.get(ExportJob, job_id)
        user = (await session.execute(select(User).options(joinedload(User.role), joinedload(User.visibility_group))
                                      .where(User.id == job.created_by))).scalar_one()
        set_actor(Actor(type="user", id=user.id, name=user.full_name))
        spec = EXPORTERS[job.entity]
        job.status = "running"
        await session.commit()
        try:
            cols = await export_columns(session, spec)
            rows = await spec.fetch(session, user, job.filter, job.columns)
            wb = Workbook()
            ws = wb.active
            ws.title = spec.label[:30]
            ws.sheet_view.rightToLeft = True
            ws.append([cols[c] for c in job.columns])
            for r in rows:
                ws.append([_xl(r.get(c)) for c in job.columns])
            buf = io.BytesIO()
            wb.save(buf)
            stamp = utcnow().strftime("%Y%m%d-%H%M")
            job.file_key = storage().put(f"exports/{current_tenant_id()}/{job.id}/{job.entity}-{stamp}.xlsx",
                                         buf.getvalue())
            job.count, job.status, job.finished_at = len(rows), "done", utcnow()
            job.expires_at = utcnow() + EXPORT_TTL
            write_audit(session, "export", entity_type=job.entity, entity_label_=spec.label,
                        meta={"job_id": str(job.id), "count": len(rows), "columns": job.columns,
                              "filtered": bool(job.filter)})
            emit(session, "export.created", "export_job", job.id,
                 {"user": user.full_name, "name": spec.label, "count": len(rows)})
            await session.commit()
            return len(rows)
        except Exception as e:  # noqa: BLE001
            await session.rollback()
            job = await session.get(ExportJob, job_id)
            job.status, job.error = "failed", type(e).__name__
            await session.commit()
            raise


def _xl(v):
    if v is None:
        return ""
    if isinstance(v, (list, tuple, set)):
        return "، ".join(str(x) for x in v)
    if isinstance(v, bool):
        return "بله" if v else "خیر"
    if isinstance(v, uuid.UUID):
        return str(v)
    return v


async def cleanup_exports(session: AsyncSession) -> int:
    old = (await session.execute(select(ExportJob).where(ExportJob.expires_at < utcnow(),
                                                        ExportJob.file_key.is_not(None)))).scalars().all()
    for j in old:
        storage().delete(j.file_key)
        j.file_key, j.status = None, "expired"
    return len(old)
