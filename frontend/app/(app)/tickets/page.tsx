"use client";
// Ticket desk (SPEC 12.3): list with SLA badges, detail with reply / internal note, status + priority change, SLA report.
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Clock3, Inbox, MessageSquareText, ShieldAlert, Timer, type LucideIcon } from "lucide-react";
import { api } from "@/lib/api";
import { faDigits } from "@/lib/fa";
import { jDateTime } from "@/lib/jalali";
import { Badge, Button, Card, Empty, Glance, Select, ListSkeleton, Num, Textarea, cn } from "@/components/ui";

const ST: Record<string, string> = { new: "جدید", in_progress: "در حال بررسی", waiting: "منتظر مشتری", resolved: "حل شده", closed: "بسته" };
const PR: Record<string, string> = { low: "کم", medium: "متوسط", high: "زیاد", urgent: "فوری" };
const PR_BAR: Record<string, string> = { low: "var(--hint)", medium: "var(--accent-2)", high: "var(--accent)", urgent: "var(--red-solid)" };
const ST_TONE: Record<string, "brand" | "info" | "warning" | "success" | "neutral"> = { new: "brand", in_progress: "info", waiting: "warning", resolved: "success", closed: "neutral" };

export default function Tickets() {
  const qc = useQueryClient();
  const [f, setF] = useState({ status: "", priority: "", breached: false });
  const [sel, setSel] = useState<string | null>(null);
  const q = new URLSearchParams(Object.entries({ status: f.status, priority: f.priority, breached: f.breached ? "true" : "" }).filter(([, v]) => v) as [string, string][]).toString();
  const list = useQuery<any[]>({ queryKey: ["tickets", q], queryFn: () => api(`/tickets?${q}`) });
  const rep = useQuery<any>({ queryKey: ["tickets-report"], queryFn: () => api("/tickets/report") });
  const sla = (t: any) => t.sla.first_breached || t.sla.resolve_breached ? <Badge tone="red" dot>تخطی از SLA</Badge> : t.sla.first_warned || t.sla.resolve_warned ? <Badge tone="amber" dot>نزدیک SLA</Badge> : null;
  const min = (v: any) => (v == null ? "—" : faDigits(v));
  return (
    <div className="space-y-5">
      <Glance title="پشتیبانی و تیکت‌ها" description="درخواست‌های مشتریان، مهلت پاسخ و وضعیت رسیدگی." icon={Inbox}
        groups={[
          ...(rep.data ? [{ caption: "۳۰ روز اخیر", tiles: [
            { label: "تیکت", value: <Num>{faDigits(rep.data.total)}</Num>, icon: Inbox, tone: "brand" as const, zero: !rep.data.total },
            { label: "پاسخ اول (دقیقه)", value: <Num>{min(rep.data.median_first_response_min)}</Num>, icon: Timer, tone: "info" as const },
            { label: "زمان حل (دقیقه)", value: <Num>{min(rep.data.median_resolution_min)}</Num>, icon: Clock3, tone: "success" as const },
            { label: "تخطی از SLA", value: <Num>{`${faDigits(rep.data.sla_breach_rate)}٪`}</Num>, icon: ShieldAlert, tone: "danger" as const, zero: !rep.data.sla_breach_rate },
          ] }] : []),
          { caption: "فهرست فعلی", tiles: [
            { label: "باز", value: <Num>{faDigits((list.data ?? []).filter((t) => !["resolved", "closed"].includes(t.status)).length)}</Num>, icon: MessageSquareText, tone: "warning", zero: !(list.data ?? []).some((t) => !["resolved", "closed"].includes(t.status)) },
            { label: "فقط SLA", value: <Num>{faDigits((list.data ?? []).filter((t) => t.sla?.first_breached || t.sla?.resolve_breached).length)}</Num>, icon: ShieldAlert, tone: "danger", zero: !(list.data ?? []).some((t) => t.sla?.first_breached || t.sla?.resolve_breached), onClick: () => setF({ ...f, breached: !f.breached }), selected: f.breached },
          ] },
        ]} />

      <div className="flex flex-wrap items-center gap-2 rounded-2xl border border-line bg-card p-3 shadow-sm">
        <Select aria-label="وضعیت" value={f.status} onChange={(e) => setF({ ...f, status: e.target.value })}><option value="">همه وضعیت‌ها</option>{Object.entries(ST).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select>
        <Select aria-label="اولویت" value={f.priority} onChange={(e) => setF({ ...f, priority: e.target.value })}><option value="">همه اولویت‌ها</option>{Object.entries(PR).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select>
        <button type="button" role="switch" aria-checked={f.breached} onClick={() => setF({ ...f, breached: !f.breached })}
          className={cn("inline-flex min-h-9 items-center gap-2 rounded-full border px-4 text-sm font-medium transition", f.breached ? "border-danger-solid bg-danger-soft text-danger" : "border-line text-hint hover:bg-ov")}>
          <ShieldAlert size={15} aria-hidden />فقط تخطی از SLA</button>
        <span className="ms-auto text-xs text-hint">{faDigits(list.data?.length ?? 0)} تیکت</span>
      </div>

      <div className="grid items-start gap-4 lg:grid-cols-2">
        <div className="space-y-3" data-testid="ticket-list">
          {list.isLoading && <Card><ListSkeleton rows={4} /></Card>}
          {(list.data ?? []).map((t) => (
            <button key={t.id} onClick={() => setSel(t.id)}
              className={cn("relative w-full overflow-hidden rounded-2xl border p-4 pe-5 text-start text-sm shadow-sm transition duration-200 hover:-translate-y-0.5 hover:shadow-md", sel === t.id ? "border-accent bg-brand-soft" : "border-line bg-card")}>
              <span className="absolute inset-y-0 right-0 w-1.5" style={{ background: PR_BAR[t.priority] ?? "var(--hint)" }} aria-hidden />
              <div className="flex items-start justify-between gap-3">
                <b className="leading-6"><span className="text-hint">#{faDigits(t.number)}</span> {t.title}</b>
                <span className="flex shrink-0 flex-wrap justify-end gap-1">{sla(t)}<Badge>{PR[t.priority]}</Badge></span></div>
              <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-hint">
                <Badge tone={ST_TONE[t.status] ?? "neutral"}>{t.status_label}</Badge>
                <span>{t.owner_name ?? "بدون مسئول"}</span><span className="num">{jDateTime(t.created_at)}</span></div></button>))}
          {list.data?.length === 0 && <Card tone="flat"><Empty icon={<Inbox size={22} />} title="تیکتی پیدا نشد" hint="با تغییر فیلتر وضعیت یا اولویت دوباره جستجو کنید." /></Card>}
        </div>
        {sel ? <Detail id={sel} onChange={() => { qc.invalidateQueries({ queryKey: ["tickets"] }); }} /> :
          <Card tone="flat" className="hidden lg:block"><Empty icon={<MessageSquareText size={22} />} title="یک تیکت را انتخاب کنید" hint="گفتگو، مهلت‌ها و پاسخ‌دادن اینجا باز می‌شود." /></Card>}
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
    <Card className="space-y-4 lg:sticky lg:top-20">
      <div><div className="text-xs text-hint">تیکت #{faDigits(t.number)}</div><h2 className="text-lg font-extrabold leading-8">{t.title}</h2></div>
      <div className="flex flex-wrap gap-2"><Select aria-label="وضعیت تیکت" value={t.status} onChange={(e) => patch.mutate({ status: e.target.value })}>{Object.entries(ST).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select>
        <Select aria-label="اولویت تیکت" value={t.priority} onChange={(e) => patch.mutate({ priority: e.target.value })}>{Object.entries(PR).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select></div>
      <div className="grid gap-2 rounded-xl bg-ov p-3 text-xs sm:grid-cols-2">
        <div><div className="text-hint">مهلت پاسخ اول</div><b className="num">{jDateTime(t.first_response_due)}</b></div>
        <div><div className="text-hint">مهلت حل</div><b className="num">{jDateTime(t.resolution_due)}</b></div></div>
      <div className="max-h-96 space-y-3 overflow-y-auto pe-1">{t.messages.map((m: any) => {
        const mine = m.direction !== "customer"; const note = m.direction === "note";
        return <div key={m.id} className={cn("max-w-[92%] rounded-2xl p-3 text-sm", mine ? "ms-auto rounded-ss-sm" : "me-auto rounded-se-sm", note ? "bg-warning-soft" : mine ? "bg-brand-soft" : "bg-ov")}>
          <b className="text-xs">{m.direction === "customer" ? "مشتری" : note ? `یادداشت داخلی — ${m.author ?? ""}` : m.author ?? "پشتیبانی"}</b>
          <p className="mt-1 whitespace-pre-wrap leading-7">{m.body}</p></div>; })}</div>
      <div className="space-y-2 border-t border-line pt-4">
        <Textarea rows={3} value={text} onChange={(e) => setText(e.target.value)} placeholder={internal ? "یادداشت داخلی (مشتری نمی‌بیند)…" : "پاسخ به مشتری…"} />
        <div className="flex flex-wrap items-center gap-3"><Button disabled={!text.trim() || send.isPending} loading={send.isPending} onClick={() => send.mutate()}>{internal ? "ثبت یادداشت داخلی" : "ارسال پاسخ (پیامک به مشتری)"}</Button>
          <label className="flex cursor-pointer items-center gap-2 text-sm"><input type="checkbox" checked={internal} onChange={(e) => setInternal(e.target.checked)} />یادداشت داخلی</label></div></div>
    </Card>);
}
