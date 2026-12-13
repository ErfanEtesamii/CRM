"use client";
// Batch review screen (SPEC 7.3.3): editable name column, remove rows, «ارسال همه», live progress, pause / resume.
import { use, useState } from "react";
import Link from "next/link";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ApiError } from "@/lib/api";
import { BATCH_TONE, MSG_TONE } from "@/lib/sms";
import { Badge, Button, Input, ListSkeleton, Num } from "@/components/ui";

const fa = (n: number) => n.toLocaleString("fa-IR");

export default function BatchPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const qc = useQueryClient();
  const [err, setErr] = useState("");
  const q = useQuery<any>({ queryKey: ["sms-batch", id], queryFn: () => api(`/sms/batches/${id}`), refetchInterval: 4000 });
  const b = q.data;
  const refresh = () => { qc.invalidateQueries({ queryKey: ["sms-batch", id] }); qc.invalidateQueries({ queryKey: ["sms-counts"] }); };
  async function act(path: string) {
    setErr("");
    try { await api(`/sms/batches/${id}/${path}`, { method: "POST" }); refresh(); } catch (e) { setErr(e instanceof ApiError ? e.message : "خطا"); }
  }
  async function rename(mid: string, name: string) {
    setErr("");
    try { await api(`/sms/messages/${mid}/name`, { method: "PATCH", json: { name } }); refresh(); } catch (e) { setErr(e instanceof ApiError ? e.message : "خطا"); }
  }
  async function remove(mid: string) {
    try { await api(`/sms/messages/${mid}/cancel`, { method: "POST" }); refresh(); } catch (e) { setErr(e instanceof ApiError ? e.message : "خطا"); }
  }
  if (!b) return <ListSkeleton rows={6} />;
  const c = b.counts ?? {};
  const done = (c.sent ?? 0) + (c.failed ?? 0);
  const reviewing = ["draft"].includes(b.status);
  return (
    <div className="space-y-4">
      <Link href="/sms" className="text-sm text-brand">← پیامک</Link>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h1 className="text-xl font-bold">{b.name} <Badge tone={BATCH_TONE[b.status]}>{b.status_label}</Badge></h1>
        <div className="flex gap-2">
          {reviewing && <Button data-testid="send-all" onClick={() => act("send")}>ارسال همه</Button>}
          {b.status === "awaiting_approval" && b.can_approve && <Button onClick={() => act("approve")}>تأیید دسته</Button>}
          {b.status === "approved" && <Button data-testid="send-all" onClick={() => act("send")}>ارسال همه</Button>}
          {b.status === "sending" && <Button variant="outline" onClick={() => act("pause")}>توقف</Button>}
          {["paused", "stopped_on_error"].includes(b.status) && <Button onClick={() => act("resume")}>ادامه</Button>}
          {b.status !== "done" && <Button variant="danger" onClick={() => act("cancel")}>لغو دسته</Button>}
        </div>
      </div>
      <p className="rounded-lg bg-card p-3 text-sm " dir="auto">{b.body}</p>
      {b.pause_reason && <p role="alert" className="rounded-lg bg-danger-soft p-3 text-sm text-danger">ارسال متوقف شد: {b.pause_reason}. بقیه‌ی پیام‌ها در صف مانده‌اند.</p>}
      {b.status === "awaiting_approval" && <p className="rounded-lg bg-warning-soft p-3 text-sm text-warning">تعداد گیرندگان از سقف {fa(b.threshold)} بیشتر است؛ پیش از ارسال باید یک تأییدکننده آن را تأیید کند.</p>}
      <div className="h-2 overflow-hidden rounded bg-card2" aria-label="پیشرفت"><div className="h-full bg-accent transition-all" style={{ width: `${b.total ? (done / b.total) * 100 : 0}%` }} /></div>
      <p className="text-sm text-hint" data-testid="batch-progress"><Num>{c.sent ?? 0}</Num> ارسال‌شده<span className="mx-1">|</span><Num>{c.remaining ?? 0}</Num> در صف<span className="mx-1">|</span><Num>{c.review ?? 0}</Num> در بازبینی<span className="mx-1">|</span><Num>{c.failed ?? 0}</Num> ناموفق از <Num>{b.total}</Num></p>
      {b.report?.skipped && Object.keys(b.report.skipped).length > 0 && <p className="text-sm text-hint">ردشده: {Object.entries(b.report.skipped).map(([k, v]) => `${k} (${fa(v as number)})`).join("، ")}</p>}
      {err && <p role="alert" className="text-sm text-danger">{err}</p>}
      <table className="w-full text-sm">
        <thead><tr className="border-b text-right text-hint"><th className="p-2">نام (قابل ویرایش)</th><th>شماره</th><th>متن</th><th>وضعیت</th><th /></tr></thead>
        <tbody>
          {b.messages.map((m: any) => (
            <tr key={m.id} data-testid="batch-msg" className="border-b align-top">
              <td className="p-2">{["pending_review", "draft"].includes(m.status) && b.can_review
                ? <Input aria-label={`نام ${m.number}`} defaultValue={m.name ?? ""} onBlur={(e) => e.target.value !== (m.name ?? "") && rename(m.id, e.target.value)} />
                : m.name}</td>
              <td dir="ltr" className="p-2">{m.number}</td>
              <td className="p-2" dir="auto">{m.body}</td>
              <td className="p-2"><Badge tone={MSG_TONE[m.status]}>{m.status_label}</Badge></td>
              <td className="p-2">{["pending_review", "draft", "queued"].includes(m.status) && <button className="text-danger" aria-label={`حذف ${m.number}`} onClick={() => remove(m.id)}>حذف</button>}</td>
            </tr>))}
        </tbody>
      </table>
    </div>
  );
}
