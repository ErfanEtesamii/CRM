"use client";
// Settings → Auto-assignment (SPEC 9.5): ordered rules, method, caps, fallback, preview of the next picks, log.
import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ApiError } from "@/lib/api";
import { Badge, Button, Input, Label, Select } from "@/components/ui";

const METHODS: Record<string, string> = { round_robin: "نوبتی", weighted: "وزنی", least_open: "کمترین باز" };
const APPLIES: Record<string, string> = { created: "هنگام ایجاد", pipeline_entered: "ورود به قیف", stage_entered: "ورود به مرحله" };

export default function AssignmentSettings() {
  const qc = useQueryClient();
  const rules = useQuery<any[]>({ queryKey: ["assign-rules"], queryFn: () => api("/assignment/rules") });
  const log = useQuery<any>({ queryKey: ["assign-log"], queryFn: () => api("/assignment/log") });
  const teams = useQuery<any>({ queryKey: ["teams-list"], queryFn: () => api("/teams") });
  const [edit, setEdit] = useState<any | null>(null);
  const [prev, setPrev] = useState<Record<string, any[]>>({});
  const [msg, setMsg] = useState<{ tone: "ok" | "err"; text: string } | null>(null);
  const bad = (e: unknown) => setMsg({ tone: "err", text: e instanceof ApiError ? e.message : e instanceof SyntaxError ? "JSON شرط‌ها نامعتبر است" : "خطا" });
  const inv = () => qc.invalidateQueries({ queryKey: ["assign-rules"] });
  const teamList: any[] = Array.isArray(teams.data) ? teams.data : teams.data?.items ?? [];

  async function save() {
    try {
      const body = { name: edit.name, order: Number(edit.order) || 0, active: edit.active ?? true, entity: edit.entity ?? "deal", applies_on: edit.applies_on ?? "created",
        conditions: (edit._cond ?? "").trim() ? JSON.parse(edit._cond) : edit._cond === undefined ? edit.conditions ?? null : null,
        target_type: "team", target_id: edit.target_id, method: edit.method ?? "round_robin", respect_attendance: !!edit.respect_attendance,
        max_open_per_user: edit.max_open_per_user ? Number(edit.max_open_per_user) : null, fallback_user_id: edit.fallback_user_id || null };
      await api(edit.id ? `/assignment/rules/${edit.id}` : "/assignment/rules", { method: edit.id ? "PUT" : "POST", json: body });
      setEdit(null); inv(); setMsg({ tone: "ok", text: "ذخیره شد" });
    } catch (e) { bad(e); }
  }
  async function del(r: any) { if (!confirm(`حذف «${r.name}»؟`)) return; try { await api(`/assignment/rules/${r.id}`, { method: "DELETE" }); inv(); } catch (e) { bad(e); } }
  async function preview(r: any) { try { setPrev({ ...prev, [r.id]: await api(`/assignment/rules/${r.id}/preview`) }); } catch (e) { bad(e); } }
  async function move(i: number, d: number) {
    const ids = (rules.data ?? []).map((r) => r.id); const j = i + d; if (j < 0 || j >= ids.length) return;
    [ids[i], ids[j]] = [ids[j], ids[i]];
    try { await api("/assignment/rules/reorder", { method: "POST", json: { ids } }); inv(); } catch (e) { bad(e); }
  }
  return (
    <div className="max-w-4xl space-y-4">
      <h1 className="text-xl font-bold">تخصیص خودکار</h1>
      <p className="text-xs text-stone-600">قوانین به ترتیب بررسی می‌شوند؛ اولین قانونی که شرطش برقرار باشد مالک را تعیین می‌کند.</p>
      {msg && <p role={msg.tone === "err" ? "alert" : "status"} className={msg.tone === "err" ? "text-sm text-red-600" : "text-sm text-green-700"}>{msg.text}</p>}
      {edit ? (
        <div className="grid gap-3 rounded-xl border p-4 md:grid-cols-2">
          <div><Label>نام</Label><Input aria-label="نام قانون" value={edit.name} onChange={(e) => setEdit({ ...edit, name: e.target.value })} /></div>
          <div><Label>تیم</Label><Select aria-label="تیم" className="w-full" value={edit.target_id ?? ""} onChange={(e) => setEdit({ ...edit, target_id: e.target.value })}>
            <option value="">—</option>{teamList.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}</Select></div>
          <div><Label>روش</Label><Select aria-label="روش" className="w-full" value={edit.method ?? "round_robin"} onChange={(e) => setEdit({ ...edit, method: e.target.value })}>
            {Object.entries(METHODS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select></div>
          <div><Label>زمان اجرا</Label><Select aria-label="زمان اجرا" className="w-full" value={edit.applies_on ?? "created"} onChange={(e) => setEdit({ ...edit, applies_on: e.target.value })}>
            {Object.entries(APPLIES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select></div>
          <div><Label>سقف معاملات باز برای هر نفر</Label><Input dir="ltr" aria-label="سقف" value={edit.max_open_per_user ?? ""} onChange={(e) => setEdit({ ...edit, max_open_per_user: e.target.value })} /></div>
          <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={!!edit.respect_attendance} onChange={(e) => setEdit({ ...edit, respect_attendance: e.target.checked })} />فقط افراد حاضر (سیستم حضور و غیاب)</label>
          <div className="md:col-span-2"><Label>شرط‌ها (JSON، اختیاری)</Label><textarea dir="ltr" aria-label="شرط‌ها" className="h-20 w-full rounded border p-2 font-mono text-xs"
            value={edit._cond ?? (edit.conditions ? JSON.stringify(edit.conditions, null, 2) : "")} onChange={(e) => setEdit({ ...edit, _cond: e.target.value })} /></div>
          <div className="flex gap-2"><Button onClick={save} disabled={!edit.name.trim() || !edit.target_id}>ذخیره</Button><Button variant="ghost" onClick={() => setEdit(null)}>انصراف</Button></div>
        </div>
      ) : <Button onClick={() => setEdit({ name: "", method: "round_robin", applies_on: "created" })}>قانون جدید</Button>}
      {(rules.data ?? []).map((r, i) => (
        <div key={r.id} className="space-y-2 rounded-xl border p-3">
          <div className="flex flex-wrap items-center gap-3">
            <span className="font-bold">{i + 1}. {r.name}</span><Badge>{METHODS[r.method]}</Badge><Badge>{APPLIES[r.applies_on]}</Badge>
            <Badge tone={r.active ? "green" : "stone"}>{r.active ? "فعال" : "غیرفعال"}</Badge>
            <span className="flex-1" />
            <Button variant="ghost" onClick={() => move(i, -1)}>↑</Button><Button variant="ghost" onClick={() => move(i, 1)}>↓</Button>
            <Button variant="ghost" onClick={() => preview(r)}>پیش‌نمایش</Button><Button variant="ghost" onClick={() => setEdit({ ...r })}>ویرایش</Button><Button variant="ghost" onClick={() => del(r)}>حذف</Button>
          </div>
          {prev[r.id] && <p className="text-xs text-stone-600">نفرات بعدی: {prev[r.id].map((p: any) => p.name ?? p.user_id).join(" ← ")}</p>}
        </div>))}
      <h2 className="pt-2 font-bold">آخرین تخصیص‌ها</h2>
      <ul className="space-y-1 text-sm">{(log.data?.items ?? log.data ?? []).slice(0, 20).map((l: any) => <li key={l.id}>{l.item_title ?? l.item_id} → {l.user_name ?? l.user_id} <span className="text-xs text-stone-500">({l.reason ?? l.method})</span></li>)}</ul>
    </div>
  );
}
