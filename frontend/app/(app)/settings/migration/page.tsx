"use client";
// Settings → Migration from Didar (SPEC 10.6): per-entity upload (idempotent), reference recovery, verification report.
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api, ApiError } from "@/lib/api";
import { Badge, Button } from "@/components/ui";
import { PageHeader } from "@/components/ui/page-header";

const ENT = [["companies", "شرکت‌ها"], ["people", "اشخاص"], ["products", "محصولات"], ["deals", "معاملات"], ["cases", "کارت‌ها"], ["activities", "فعالیت‌ها"]] as const;

export default function MigrationSettings() {
  const [res, setRes] = useState<Record<string, any>>({});
  const [msg, setMsg] = useState<{ tone: "ok" | "err"; text: string } | null>(null);
  const report = useQuery<any>({ queryKey: ["mig-report"], queryFn: () => api("/migration/didar/report"), enabled: false });
  const bad = (e: unknown) => setMsg({ tone: "err", text: e instanceof ApiError ? e.message : "خطا" });
  async function upload(entity: string, file: File) {
    const fd = new FormData(); fd.append("file", file);
    try { setRes({ ...res, [entity]: await api(`/migration/didar/import/${entity}`, { method: "POST", body: fd }) }); } catch (e) { bad(e); }
  }
  async function recover() { try { const r = await api("/migration/didar/recover-refs", { method: "POST" }); setMsg({ tone: "ok", text: `${r.recovered} شناسهٔ همگام‌سازی بازیابی شد` }); } catch (e) { bad(e); } }
  const r = report.data;
  return (
    <div className="space-y-4">
      <PageHeader title="مهاجرت از دیدار" description="فایل خروجی هر بخش را به همین ترتیب بارگذاری کنید. اجرای دوباره فقط به‌روزرسانی می‌کند و رکورد تکراری نمی‌سازد." />
      {msg && <p role={msg.tone === "err" ? "alert" : "status"} className={`rounded-xl px-4 py-3 text-sm ${msg.tone === "err" ? "bg-danger-soft text-danger" : "bg-success-soft text-success"}`}>{msg.text}</p>}
      <div className="grid gap-3 md:grid-cols-2">
      {ENT.map(([k, l], i) => (
        <div key={k} className="space-y-3 rounded-2xl border border-line bg-card p-4 shadow-sm transition hover:shadow-md">
          <div className="flex items-center gap-3"><span className="flex h-9 w-9 items-center justify-center rounded-full bg-brand-soft text-sm font-black text-brand">{i + 1}</span><b className="text-base">{l}</b></div>
          <input type="file" aria-label={`فایل ${l}`} accept=".xlsx,.csv" onChange={(e) => e.target.files?.[0] && upload(k, e.target.files[0])}
            className="w-full rounded-xl border border-dashed border-line bg-ov p-3 text-sm file:me-3 file:cursor-pointer file:rounded-lg file:border-0 file:bg-accent file:px-3 file:py-1.5 file:font-bold file:text-on-accent" />
          {res[k] && <div className="space-y-1 text-xs"><div className="flex flex-wrap gap-1.5"><Badge tone="success">ایجاد {res[k].created}</Badge><Badge tone="info">به‌روزرسانی {res[k].updated}</Badge><Badge tone="neutral">ردشده {res[k].skipped}</Badge></div>
            {res[k].errors?.slice(0, 5).map((x: any, i: number) => <span key={i} className="block text-danger">ردیف {x.row}: {x.error}</span>)}</div>}
        </div>))}
      </div>
      <div className="flex gap-2"><Button variant="ghost" onClick={recover}>بازیابی شناسهٔ همگام‌سازی از توضیحات</Button><Button onClick={() => report.refetch()}>گزارش تطبیق</Button></div>
      {r && <div className="space-y-3 rounded-2xl border border-line bg-card p-4 text-sm shadow-sm">
        <Badge tone={r.ok ? "green" : "red"}>{r.ok ? "بدون اختلاف" : `${r.differences.length} اختلاف`}</Badge>
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 md:grid-cols-6">{Object.entries(r.counts).map(([k, v]) => <div key={k} className="rounded-xl bg-ov p-3 text-center text-xs text-hint">{k}<b className="block text-lg text-text">{String(v)}</b></div>)}</div>
        <table className="w-full text-xs"><tbody>{Object.entries(r.open_deals).map(([k, v]: any) => <tr key={k}><td>{k}</td><td>{v.count}</td><td>{Number(v.amount).toLocaleString("fa-IR")}</td></tr>)}</tbody></table>
        {r.differences.map((d: any, i: number) => <pre key={i} dir="ltr" className="text-xs text-danger">{JSON.stringify(d)}</pre>)}
      </div>}
    </div>
  );
}
