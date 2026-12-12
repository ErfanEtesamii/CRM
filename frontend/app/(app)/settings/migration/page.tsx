"use client";
// Settings → Migration from Didar (SPEC 10.6): per-entity upload (idempotent), reference recovery, verification report.
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api, ApiError } from "@/lib/api";
import { Badge, Button, Label } from "@/components/ui";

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
    <div className="max-w-4xl space-y-4">
      <h1 className="text-xl font-bold">مهاجرت از دیدار</h1>
      <p className="text-xs text-stone-600">ترتیب: شرکت‌ها ← اشخاص ← محصولات ← معاملات ← کارت‌ها ← فعالیت‌ها. اجرای دوباره فقط به‌روزرسانی می‌کند و رکورد تکراری نمی‌سازد.</p>
      {msg && <p role={msg.tone === "err" ? "alert" : "status"} className={msg.tone === "err" ? "text-sm text-red-600" : "text-sm text-green-700"}>{msg.text}</p>}
      {ENT.map(([k, l]) => (
        <div key={k} className="space-y-1 rounded-xl border p-3">
          <Label>{l}</Label><input type="file" aria-label={`فایل ${l}`} accept=".xlsx,.csv" onChange={(e) => e.target.files?.[0] && upload(k, e.target.files[0])} />
          {res[k] && <p className="text-xs">ایجاد {res[k].created} · به‌روزرسانی {res[k].updated} · ردشده {res[k].skipped}{res[k].errors?.slice(0, 5).map((x: any, i: number) => <span key={i} className="block text-red-600">ردیف {x.row}: {x.error}</span>)}</p>}
        </div>))}
      <div className="flex gap-2"><Button variant="ghost" onClick={recover}>بازیابی شناسهٔ همگام‌سازی از توضیحات</Button><Button onClick={() => report.refetch()}>گزارش تطبیق</Button></div>
      {r && <div className="space-y-2 rounded-xl border p-3 text-sm">
        <Badge tone={r.ok ? "green" : "red"}>{r.ok ? "بدون اختلاف" : `${r.differences.length} اختلاف`}</Badge>
        <p>{Object.entries(r.counts).map(([k, v]) => `${k}: ${v}`).join(" · ")}</p>
        <table className="w-full text-xs"><tbody>{Object.entries(r.open_deals).map(([k, v]: any) => <tr key={k}><td>{k}</td><td>{v.count}</td><td>{Number(v.amount).toLocaleString("fa-IR")}</td></tr>)}</tbody></table>
        {r.differences.map((d: any, i: number) => <pre key={i} dir="ltr" className="text-xs text-red-600">{JSON.stringify(d)}</pre>)}
      </div>}
    </div>
  );
}
