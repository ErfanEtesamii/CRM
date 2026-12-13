"use client";
// Goals: progress with the expected-pace marker, create / delete.
import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ApiError } from "@/lib/api";
import { faDigits } from "@/lib/fa";
import { Badge, Button, Card, Input, Label } from "@/components/ui";

const KINDS: Record<string, string> = { deals_added: "معاملات افزوده‌شده", deals_advanced: "معاملات جلو رفته (به یک مرحله)", deals_won: "معاملات موفق", activities_done: "فعالیت‌های انجام‌شده" };
const PERIOD: Record<string, string> = { monthly: "ماهانه", seasonal: "فصلی", yearly: "سالانه" };
export default function Goals() {
  const qc = useQueryClient();
  const q = useQuery<any[]>({ queryKey: ["goals"], queryFn: () => api("/analytics/goals") });
  const pipes = useQuery<any[]>({ queryKey: ["pipelines-all"], queryFn: async () => (await api("/pipelines?kind=deal")).items });
  const [f, setF] = useState({ name: "", kind: "deals_won", unit: "count", pipeline_id: "", stage_id: "", period: "monthly", recurring: true, start_date: new Date().toISOString().slice(0, 10), target: "" });
  const [err, setErr] = useState("");
  const stages = (pipes.data ?? []).find((p: any) => p.id === f.pipeline_id)?.stages ?? [];
  async function add() {
    setErr("");
    try { await api("/analytics/goals", { method: "POST", json: { name: f.name, kind: f.kind, unit: f.unit, pipeline_id: f.pipeline_id || null, stage_id: f.stage_id || null, period: f.period, recurring: f.recurring, start_date: f.start_date, target: Number(f.target) } });
      setF({ ...f, name: "", target: "" }); qc.invalidateQueries({ queryKey: ["goals"] }); } catch (e) { setErr(e instanceof ApiError ? e.message : "خطا"); }
  }
  async function del(id: string) { await api(`/analytics/goals/${id}`, { method: "DELETE" }); qc.invalidateQueries({ queryKey: ["goals"] }); }
  const sel = "rounded border px-2 py-1 text-sm";
  return (
    <div className="max-w-3xl space-y-4">
      <h1 className="text-xl font-bold">اهداف</h1>
      {(q.data ?? []).map((g) => (
        <Card key={g.id} className="space-y-1 text-sm">
          <div className="flex items-center gap-2"><b>{g.name}</b><Badge tone="brand">{KINDS[g.kind]}</Badge><span className="text-xs text-stone-500">{PERIOD[g.period]}</span>{g.behind && <Badge tone="red">عقب‌تر از برنامه</Badge>}<button className="ms-auto text-xs text-red-600" onClick={() => del(g.id)}>حذف</button></div>
          <div className="relative h-3 rounded bg-stone-200" title={`مورد انتظار تا امروز: ${faDigits(Math.round(g.expected))}`}><div className={`h-3 rounded ${g.behind ? "bg-amber-500" : "bg-green-600"}`} style={{ width: `${Math.min(100, (g.ratio ?? 0) * 100)}%` }} /><i className="absolute top-[-3px] h-[18px] w-0.5 bg-stone-800" style={{ insetInlineStart: `${Math.min(100, g.elapsed_share * 100)}%` }} /></div>
          <div className="text-xs text-stone-600">{faDigits(g.achieved)} از {faDigits(g.target)} {g.unit === "amount" ? "ریال" : ""} · مورد انتظار تا امروز {faDigits(Math.round(g.expected))}</div>
        </Card>))}
      <Card className="space-y-2"><h2 className="font-medium">هدف جدید</h2>
        <div><Label htmlFor="n">نام</Label><Input id="n" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></div>
        <div className="flex flex-wrap gap-2">
          <select aria-label="نوع" className={sel} value={f.kind} onChange={(e) => setF({ ...f, kind: e.target.value })}>{Object.entries(KINDS).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select>
          <select aria-label="واحد" className={sel} value={f.unit} onChange={(e) => setF({ ...f, unit: e.target.value })}><option value="count">تعداد</option><option value="amount">مبلغ</option></select>
          <select aria-label="کاریز" className={sel} value={f.pipeline_id} onChange={(e) => setF({ ...f, pipeline_id: e.target.value, stage_id: "" })}><option value="">همه‌ی کاریزها</option>{(pipes.data ?? []).filter((p: any) => p.kind === "deal").map((p: any) => <option key={p.id} value={p.id}>{p.name}</option>)}</select>
          {f.kind === "deals_advanced" && <select aria-label="مرحله" className={sel} value={f.stage_id} onChange={(e) => setF({ ...f, stage_id: e.target.value })}><option value="">مرحله…</option>{stages.map((s: any) => <option key={s.id} value={s.id}>{s.name}</option>)}</select>}
          <select aria-label="دوره" className={sel} value={f.period} onChange={(e) => setF({ ...f, period: e.target.value })}>{Object.entries(PERIOD).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select>
          <Input type="date" dir="ltr" className="w-40" value={f.start_date} onChange={(e) => setF({ ...f, start_date: e.target.value })} />
          <Input placeholder="هدف" className="w-32" value={f.target} onChange={(e) => setF({ ...f, target: e.target.value })} />
        </div>
        <label className="flex gap-2 text-sm"><input type="checkbox" checked={f.recurring} onChange={(e) => setF({ ...f, recurring: e.target.checked })} />تکرار در هر دوره</label>
        {err && <p role="alert" className="text-sm text-red-600">{err}</p>}
        <Button disabled={!f.name || !f.target} onClick={add}>افزودن</Button></Card>
    </div>
  );
}
