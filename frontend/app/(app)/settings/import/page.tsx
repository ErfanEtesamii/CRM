"use client";
// Import wizard (SPEC 3.4): upload -> column mapping -> options -> dry run -> background run
// with progress -> error file -> undo.
import { useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Upload } from "lucide-react";
import { api, ApiError, download, upload } from "@/lib/api";
import { faDigits } from "@/lib/fa";
import { jDateTime } from "@/lib/jalali";
import { Badge, Button, Card, Label, Select } from "@/components/ui";

const STATUS: Record<string, [string, any]> = { uploaded: ["بارگذاری شده", "stone"], queued: ["در صف", "amber"], running: ["در حال اجرا", "amber"],
  done: ["انجام شد", "green"], failed: ["خطا", "red"], undone: ["برگشت خورد", "stone"] };
const COUNT_LABELS: [string, string][] = [["new", "جدید"], ["updated", "به‌روزرسانی"], ["skipped", "رد شد"], ["errors", "خطا"]];

export default function ImportPage() {
  const qc = useQueryClient();
  const [entity, setEntity] = useState("person");
  const [job, setJob] = useState<any>(null);
  const [mapping, setMapping] = useState<Record<string, string>>({});
  const [opts, setOpts] = useState<any>({ dedupe_key: "mobile", on_match: "skip", default_owner_id: "", group_id: "" });
  const [dry, setDry] = useState<any>(null);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const users = useQuery({ queryKey: ["users"], queryFn: () => api("/users") });
  const groups = useQuery({ queryKey: ["contact-groups", entity], queryFn: () => api(`/contact-groups?entity=${entity}`) });
  const history = useQuery({ queryKey: ["imports"], queryFn: () => api("/imports") });
  const running = useQuery({ queryKey: ["import", job?.id], enabled: !!job?.id && ["queued", "running"].includes(job?.status),
    queryFn: () => api(`/imports/${job.id}`), refetchInterval: 1500 });
  useEffect(() => { if (running.data) { setJob((j: any) => ({ ...j, ...running.data })); if (["done", "failed"].includes(running.data.status)) qc.invalidateQueries({ queryKey: ["imports"] }); } }, [running.data, qc]);

  async function onFile(f: File | undefined) {
    if (!f) return;
    setErr(""); setDry(null); setBusy(true);
    try {
      const j = await upload(`/imports/${entity}/upload`, f);
      setJob(j); setMapping(j.suggested_mapping);
    } catch (e) { setErr((e as ApiError).message); } finally { setBusy(false); }
  }
  const options = () => ({ ...opts, default_owner_id: opts.default_owner_id || null, group_id: opts.group_id || null });
  async function runDry() {
    setBusy(true); setErr("");
    try { setDry(await api(`/imports/${job.id}/dry-run`, { method: "POST", json: { mapping, options: options() } })); }
    catch (e) { setErr((e as ApiError).message); } finally { setBusy(false); }
  }
  async function runReal() {
    setBusy(true);
    try { setJob({ ...job, ...(await api(`/imports/${job.id}/run`, { method: "POST", json: { mapping, options: options() } })) }); qc.invalidateQueries({ queryKey: ["imports"] }); }
    catch (e) { setErr((e as ApiError).message); } finally { setBusy(false); }
  }
  async function undo(id: string) {
    if (!confirm("همه رکوردهایی که این فایل ساخته حذف شوند؟")) return;
    const r = await api(`/imports/${id}/undo`, { method: "POST" });
    alert(`${faDigits(r.removed)} رکورد حذف شد`);
    qc.invalidateQueries({ queryKey: ["imports"] });
  }
  const counts = (c: any) => c && <div className="flex flex-wrap gap-2">{COUNT_LABELS.map(([k, l]) => <Badge key={k} tone={k === "errors" && c[k] ? "red" : "stone"}>{l}: {faDigits(c[k] ?? 0)}</Badge>)}</div>;
  const progress = job && job.total ? Math.round((job.processed / job.total) * 100) : 0;

  return (
    <div className="max-w-5xl space-y-4">
      <h1 className="text-xl font-bold">ورود اطلاعات از اکسل</h1>
      <Card className="space-y-3">
        <div className="flex flex-wrap items-end gap-3">
          <div><Label htmlFor="imp-ent">نوع اطلاعات</Label>
            <Select id="imp-ent" value={entity} onChange={(e) => { setEntity(e.target.value); setJob(null); setDry(null); }}>
              <option value="person">اشخاص</option><option value="company">شرکت‌ها</option></Select></div>
          <label className="flex cursor-pointer items-center gap-2 rounded-lg border border-dashed px-4 py-2 text-sm hover:bg-stone-50">
            <Upload size={16} /> انتخاب فایل xlsx یا csv
            <input type="file" accept=".xlsx,.csv" className="hidden" onChange={(e) => onFile(e.target.files?.[0])} aria-label="فایل ورود اطلاعات" />
          </label>
          {job && <span className="text-sm text-stone-600">{job.filename} — {faDigits(job.total)} ردیف (سطر عنوان: {faDigits(job.header_row ?? "")})</span>}
        </div>
        {err && <p role="alert" className="text-sm text-red-600">{err}</p>}
      </Card>

      {job && job.status === "uploaded" && (
        <Card className="space-y-3">
          <h2 className="font-medium">۱. تطبیق ستون‌ها</h2>
          <div className="grid gap-2 md:grid-cols-2">
            {job.headers.map((h: string, i: number) => (
              <div key={i} className="flex items-center gap-2 text-sm">
                <span className="w-40 truncate" title={h}>{h}</span>
                <span className="w-32 truncate text-xs text-stone-400">{job.preview?.[0]?.[i] ?? ""}</span>
                <Select aria-label={`فیلد ستون ${h}`} value={mapping[String(i)] ?? ""} onChange={(e) => setMapping({ ...mapping, [String(i)]: e.target.value })}>
                  <option value="">— وارد نشود —</option>
                  {job.fields.map((f: any) => <option key={f.key} value={f.key}>{f.label}{f.required ? " *" : ""}</option>)}
                </Select>
              </div>
            ))}
          </div>
          <h2 className="font-medium">۲. تنظیمات</h2>
          <div className="grid gap-2 md:grid-cols-4">
            <div><Label htmlFor="o-key">تشخیص تکراری با</Label><Select id="o-key" value={opts.dedupe_key} onChange={(e) => setOpts({ ...opts, dedupe_key: e.target.value })}>
              {Object.entries(job.dedupe_keys).map(([k, l]: any) => <option key={k} value={k}>{l}</option>)}</Select></div>
            <div><Label htmlFor="o-match">اگر تکراری بود</Label><Select id="o-match" value={opts.on_match} onChange={(e) => setOpts({ ...opts, on_match: e.target.value })}>
              {Object.entries(job.on_match).map(([k, l]: any) => <option key={k} value={k}>{l}</option>)}</Select></div>
            <div><Label htmlFor="o-owner">مسئول پیش‌فرض</Label><Select id="o-owner" value={opts.default_owner_id} onChange={(e) => setOpts({ ...opts, default_owner_id: e.target.value })}>
              <option value="">بدون مسئول</option>{(users.data ?? []).filter((u: any) => u.is_active).map((u: any) => <option key={u.id} value={u.id}>{u.full_name}</option>)}</Select></div>
            <div><Label htmlFor="o-group">افزودن به گروه</Label><Select id="o-group" value={opts.group_id} onChange={(e) => setOpts({ ...opts, group_id: e.target.value })}>
              <option value="">—</option>{(groups.data ?? []).map((g: any) => <option key={g.id} value={g.id}>{g.name}</option>)}</Select></div>
          </div>
          <Button variant="outline" disabled={busy} onClick={runDry}>۳. اجرای آزمایشی</Button>
          {dry && (
            <div className="space-y-2">
              {counts(dry.counts)}
              <div className="max-h-72 overflow-auto rounded border">
                <table className="w-full text-xs">
                  <thead className="sticky top-0 bg-stone-50"><tr><th className="p-1">نتیجه</th>{dry.headers.map((h: string, i: number) => <th key={i} className="p-1 text-right">{h}</th>)}</tr></thead>
                  <tbody>{dry.sample.map((r: any, i: number) => (
                    <tr key={i} className={`border-t ${r.outcome === "error" ? "bg-red-50" : ""}`}>
                      <td className="p-1 whitespace-nowrap">{r.outcome_label}{r.error && <span className="block text-red-600">{r.error}</span>}</td>
                      {r.row.map((c: string, j: number) => <td key={j} className="p-1">{c}</td>)}
                    </tr>))}</tbody>
                </table>
              </div>
              <Button disabled={busy} onClick={runReal}>۴. ورود نهایی</Button>
            </div>
          )}
        </Card>
      )}

      {job && job.status !== "uploaded" && (
        <Card className="space-y-2">
          <div className="flex items-center gap-2"><h2 className="font-medium">{job.filename}</h2><Badge tone={STATUS[job.status]?.[1]}>{STATUS[job.status]?.[0]}</Badge></div>
          <div className="h-2 w-full rounded bg-stone-100" role="progressbar" aria-valuenow={progress} aria-valuemin={0} aria-valuemax={100}>
            <div className="h-2 rounded bg-brand transition-all" style={{ width: `${job.status === "done" ? 100 : progress}%` }} />
          </div>
          {counts(job.counts)}
          {job.has_errors && <Button variant="outline" onClick={() => download(`/imports/${job.id}/errors`, "import-errors.xlsx")}>دانلود فایل خطاها</Button>}
        </Card>
      )}

      <Card className="p-0">
        <h2 className="p-3 font-medium">سابقه ورود اطلاعات</h2>
        <table className="w-full text-sm">
          <thead className="bg-stone-50 text-stone-500 dark:bg-stone-800"><tr>{["فایل", "نوع", "تاریخ", "وضعیت", "نتیجه", ""].map((h) => <th key={h} className="p-2 text-right font-medium">{h}</th>)}</tr></thead>
          <tbody>{(history.data ?? []).map((j: any) => (
            <tr key={j.id} className="border-t">
              <td className="p-2">{j.filename}</td><td className="p-2">{j.entity === "person" ? "اشخاص" : "شرکت‌ها"}</td>
              <td className="p-2">{jDateTime(j.created_at)}</td><td className="p-2"><Badge tone={STATUS[j.status]?.[1]}>{STATUS[j.status]?.[0]}</Badge></td>
              <td className="p-2">{counts(j.counts)}</td>
              <td className="flex gap-1 p-2">
                {j.has_errors && <Button variant="ghost" onClick={() => download(`/imports/${j.id}/errors`, "import-errors.xlsx")}>خطاها</Button>}
                {["done", "failed"].includes(j.status) && <Button variant="ghost" onClick={() => undo(j.id)}>برگرداندن</Button>}
              </td>
            </tr>))}</tbody>
        </table>
      </Card>
    </div>
  );
}
