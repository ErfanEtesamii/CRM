"use client";
// Exports (SPEC 3.4): pick entity + columns, background job, files kept 30 days.
import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ApiError, download } from "@/lib/api";
import { faDigits } from "@/lib/fa";
import { jDate } from "@/lib/jalali";
import { Badge, Button, Card, Label, Select } from "@/components/ui";
import { PageHeader } from "@/components/ui/page-header";

export default function ExportPage() {
  const qc = useQueryClient();
  const [entity, setEntity] = useState("person");
  const [picked, setPicked] = useState<string[] | null>(null);
  const [msg, setMsg] = useState("");
  const cols = useQuery({ queryKey: ["export-cols", entity], queryFn: () => api(`/exports/columns/${entity}`) });
  const list = useQuery({ queryKey: ["exports"], queryFn: () => api("/exports"), refetchInterval: 5000 });
  const chosen = picked ?? (cols.data ?? []).filter((c: any) => c.default).map((c: any) => c.key);
  async function make() {
    try { await api("/exports", { method: "POST", json: { entity, columns: chosen } }); setMsg("ساخته شد"); qc.invalidateQueries({ queryKey: ["exports"] }); }
    catch (e) { setMsg((e as ApiError).message); }
  }
  return (
    <div className="space-y-4">
      <PageHeader title="خروجی اکسل" description="ستون‌های دلخواه را انتخاب کنید و فایل را بسازید؛ فایل‌ها ۳۰ روز نگه داشته می‌شوند." />
      <Card className="space-y-3">
        <div className="w-48"><Label htmlFor="ex-ent">نوع اطلاعات</Label>
          <Select id="ex-ent" value={entity} onChange={(e) => { setEntity(e.target.value); setPicked(null); }}>
            <option value="person">اشخاص</option><option value="company">شرکت‌ها</option></Select></div>
        <div className="flex flex-wrap gap-2">
          {(cols.data ?? []).map((c: any) => (
            <label key={c.key} className="flex cursor-pointer items-center gap-1.5 rounded-full border border-line bg-ov px-3 py-1.5 text-xs transition hover:bg-brand-soft hover:text-brand">
              <input type="checkbox" checked={chosen.includes(c.key)} onChange={(e) => setPicked(e.target.checked ? [...chosen, c.key] : chosen.filter((x: string) => x !== c.key))} /> {c.label}
            </label>
          ))}
        </div>
        <p className="rounded-xl bg-ov p-3 text-xs leading-6 text-hint">فقط رکوردهایی که اجازه دیدنشان را دارید در فایل می‌آیند. برای خروجی از یک فیلتر، از دکمه «خروجی اکسل» در صفحه اشخاص استفاده کنید.</p>
        <Button onClick={make}>ساخت فایل</Button> {msg && <span role="status" className="rounded-lg bg-success-soft px-3 py-1.5 text-sm text-success">{msg}</span>}
      </Card>
      <Card className="overflow-hidden p-0">
        <table className="w-full text-sm">
          <thead className="bg-card2 text-xs text-hint"><tr>{["تاریخ", "نوع", "تعداد", "کاربر", "وضعیت", ""].map((h) => <th key={h} className="p-3 text-right font-medium">{h}</th>)}</tr></thead>
          <tbody>{(list.data ?? []).map((j: any) => (
            <tr key={j.id} className="border-t border-line transition hover:bg-ov">
              <td className="p-3">{j.created_at_jalali}</td><td className="p-3">{j.entity_label}</td><td className="p-3">{faDigits(j.count)}</td>
              <td className="p-3">{j.user}</td>
              <td className="p-3">{j.status === "done" ? <Badge tone="green">آماده تا {jDate(j.expires_at)}</Badge> : j.status === "expired" ? <Badge>منقضی</Badge> : <Badge tone="amber">{j.status}</Badge>}</td>
              <td className="p-3">{j.downloadable && <Button variant="ghost" onClick={() => download(`/exports/${j.id}/download`, `${j.entity}-export.xlsx`)}>دانلود</Button>}</td>
            </tr>))}</tbody>
        </table>
      </Card>
    </div>
  );
}
