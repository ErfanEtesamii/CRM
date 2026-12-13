"use client";
// Ticket desk (SPEC 12.3): list with SLA badges, detail with reply / internal note, status + priority change, SLA report.
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { faDigits } from "@/lib/fa";
import { jDateTime } from "@/lib/jalali";
import { Badge, Button, Card, Empty, Select, ListSkeleton } from "@/components/ui";
import { PageHeader } from "@/components/ui/page-header";

const ST: Record<string, string> = { new: "جدید", in_progress: "در حال بررسی", waiting: "منتظر مشتری", resolved: "حل شده", closed: "بسته" };
const PR: Record<string, string> = { low: "کم", medium: "متوسط", high: "زیاد", urgent: "فوری" };

export default function Tickets() {
  const qc = useQueryClient();
  const [f, setF] = useState({ status: "", priority: "", breached: false });
  const [sel, setSel] = useState<string | null>(null);
  const q = new URLSearchParams(Object.entries({ status: f.status, priority: f.priority, breached: f.breached ? "true" : "" }).filter(([, v]) => v) as [string, string][]).toString();
  const list = useQuery<any[]>({ queryKey: ["tickets", q], queryFn: () => api(`/tickets?${q}`) });
  const rep = useQuery<any>({ queryKey: ["tickets-report"], queryFn: () => api("/tickets/report") });
  const sla = (t: any) => t.sla.first_breached || t.sla.resolve_breached ? <Badge tone="red">تخطی از SLA</Badge> : t.sla.first_warned || t.sla.resolve_warned ? <Badge tone="amber">نزدیک SLA</Badge> : null;
  return (
    <div className="space-y-5">
      <PageHeader title="پشتیبانی و تیکت‌ها" description="درخواست‌های مشتریان، مهلت پاسخ و وضعیت رسیدگی." />
      <div className="flex flex-wrap items-center gap-2">
        <Select aria-label="وضعیت" value={f.status} onChange={(e) => setF({ ...f, status: e.target.value })}><option value="">همه وضعیت‌ها</option>{Object.entries(ST).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select>
        <Select aria-label="اولویت" value={f.priority} onChange={(e) => setF({ ...f, priority: e.target.value })}><option value="">همه اولویت‌ها</option>{Object.entries(PR).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select>
        <label className="flex items-center gap-1 text-sm"><input type="checkbox" checked={f.breached} onChange={(e) => setF({ ...f, breached: e.target.checked })} />فقط تخطی از SLA</label></div>
      {rep.data && <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Card><div className="text-sm text-hint">تیکت‌های ۳۰ روز اخیر</div><div className="text-2xl font-extrabold num">{faDigits(rep.data.total)}</div></Card>
        <Card><div className="text-sm text-hint">میانه‌ی پاسخ اول (دقیقه)</div><div className="text-2xl font-extrabold num">{rep.data.median_first_response_min == null ? "—" : faDigits(rep.data.median_first_response_min)}</div></Card>
        <Card><div className="text-sm text-hint">میانه‌ی زمان حل (دقیقه)</div><div className="text-2xl font-extrabold num">{rep.data.median_resolution_min == null ? "—" : faDigits(rep.data.median_resolution_min)}</div></Card>
        <Card><div className="text-sm text-hint">نرخ تخطی از SLA</div><div className="text-2xl font-extrabold num">{faDigits(rep.data.sla_breach_rate)}٪</div></Card></div>}
      <div className="grid gap-4 md:grid-cols-2">
        <div className="space-y-2" data-testid="ticket-list">{(list.data ?? []).map((t) => (
          <button key={t.id} onClick={() => setSel(t.id)} className={`w-full rounded-xl border p-3 text-start text-sm transition hover:-translate-y-0.5 hover:shadow-lift ${sel === t.id ? "border-accent bg-brand-soft" : "border-line bg-card"}`}>
            <div className="flex justify-between"><b>{faDigits(t.number)} — {t.title}</b><span className="flex gap-1">{sla(t)}<Badge>{PR[t.priority]}</Badge></span></div>
            <div className="text-xs text-hint">{t.status_label} · {t.owner_name ?? "بدون مسئول"} · {jDateTime(t.created_at)}</div></button>))}
          {list.data?.length === 0 && <Empty title="تیکتی پیدا نشد" hint="با تغییر فیلتر وضعیت یا اولویت دوباره جستجو کنید." />}</div>
        {sel && <Detail id={sel} onChange={() => { qc.invalidateQueries({ queryKey: ["tickets"] }); }} />}
      </div>
    </div>);
}

function Detail({ id, onChange }: { id: string; onChange: () => void }) {
  const qc = useQueryClient(); const [text, setText] = useState(""); const [internal, setInternal] = useState(false);
  const d = useQuery<any>({ queryKey: ["ticket", id], queryFn: () => api(`/tickets/${id}`) });
  const refresh = () => { qc.invalidateQueries({ queryKey: ["ticket", id] }); onChange(); };
  const send = useMutation({ mutationFn: () => api(`/tickets/${id}/reply`, { method: "POST", json: { body: text, internal } }), onSuccess: () => { setText(""); refresh(); } });
  const patch = useMutation({ mutationFn: (b: any) => api(`/tickets/${id}`, { method: "PATCH", json: b }), onSuccess: refresh });
  const t = d.data; if (!t) return <Card><ListSkeleton rows={5} /></Card>;
  return (
    <Card className="space-y-3">
      <h2 className="font-bold">{faDigits(t.number)} — {t.title}</h2>
      <div className="flex gap-2"><Select aria-label="وضعیت تیکت" value={t.status} onChange={(e) => patch.mutate({ status: e.target.value })}>{Object.entries(ST).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select>
        <Select aria-label="اولویت تیکت" value={t.priority} onChange={(e) => patch.mutate({ priority: e.target.value })}>{Object.entries(PR).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select></div>
      <p className="text-xs text-hint">مهلت پاسخ اول: {jDateTime(t.first_response_due)} · مهلت حل: {jDateTime(t.resolution_due)}</p>
      <div className="max-h-80 space-y-2 overflow-y-auto">{t.messages.map((m: any) => <div key={m.id} className={`rounded-lg p-2 text-sm ${m.direction === "customer" ? "bg-ov" : m.direction === "note" ? "bg-warning-soft" : "bg-brand-soft"}`}><b className="text-xs">{m.direction === "customer" ? "مشتری" : m.direction === "note" ? `یادداشت داخلی — ${m.author ?? ""}` : m.author ?? "پشتیبانی"}</b><p className="whitespace-pre-wrap">{m.body}</p></div>)}</div>
      <textarea className="w-full text-sm" rows={3} value={text} onChange={(e) => setText(e.target.value)} placeholder="پاسخ…" />
      <div className="flex items-center gap-3"><Button disabled={!text.trim() || send.isPending} onClick={() => send.mutate()}>{internal ? "ثبت یادداشت داخلی" : "ارسال پاسخ (پیامک به مشتری)"}</Button>
        <label className="flex items-center gap-1 text-sm"><input type="checkbox" checked={internal} onChange={(e) => setInternal(e.target.checked)} />یادداشت داخلی</label></div>
    </Card>);
}
