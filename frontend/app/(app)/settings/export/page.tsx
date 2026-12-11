"use client";
// Exports (SPEC 3.4): pick entity + columns, background job, files kept 30 days.
import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ApiError, download } from "@/lib/api";
import { faDigits } from "@/lib/fa";
import { jDate } from "@/lib/jalali";
import { Badge, Button, Card, Label, Select } from "@/components/ui";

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
    <div className="max-w-4xl space-y-4">
      <h1 className="text-xl font-bold">خروجی اکسل</h1>
      <Card className="space-y-3">
        <div className="w-48"><Label htmlFor="ex-ent">نوع اطلاعات</Label>
          <Select id="ex-ent" value={entity} onChange={(e) => { setEntity(e.target.value); setPicked(null); }}>
            <option value="person">اشخاص</option><option value="company">شرکت‌ها</option></Select></div>
        <div className="flex flex-wrap gap-2">
          {(cols.data ?? []).map((c: any) => (
            <label key={c.key} className="flex items-center gap-1 rounded-full border px-2 py-0.5 text-xs">
              <input type="checkbox" checked={chosen.includes(c.key)} onChange={(e) => setPicked(e.target.checked ? [...chosen, c.key] : chosen.filter((x: string) => x !== c.key))} /> {c.label}
            </label>
          ))}
        </div>
        <p className="text-xs text-stone-500">فقط رکوردهایی که اجازه دیدنشان را دارید در فایل می‌آیند. برای خروجی از یک فیلتر، از دکمه «خروجی اکسل» در صفحه اشخاص استفاده کنید.</p>
        <Button onClick={make}>ساخت فایل</Button> {msg && <span role="status" className="text-sm text-stone-600">{msg}</span>}
      </Card>
      <Card className="p-0">
        <table className="w-full text-sm">
          <thead className="bg-stone-50 text-stone-500 dark:bg-stone-800"><tr>{["تاریخ", "نوع", "تعداد", "کاربر", "وضعیت", ""].map((h) => <th key={h} className="p-3 text-right font-medium">{h}</th>)}</tr></thead>
          <tbody>{(list.data ?? []).map((j: any) => (
            <tr key={j.id} className="border-t">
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
