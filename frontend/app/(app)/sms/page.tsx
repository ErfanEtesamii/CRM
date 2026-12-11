"use client";
// SMS inbox (SPEC 7.5): folders (ورودی / ارسال‌شده / زمان‌بندی‌شده / دسته‌ها / در انتظار بازبینی), line filter,
// all / unread, conversation view with a reply box.
import { useState } from "react";
import Link from "next/link";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ApiError } from "@/lib/api";
import { useSmsCounts, useSmsLines, MSG_TONE, BATCH_TONE } from "@/lib/sms";
import { Badge, Button, Empty, Input, Select, cn } from "@/components/ui";
import SendDialog from "@/components/sms/send-dialog";

const FOLDERS = [
  { key: "inbox", label: "ورودی", count: "inbox" }, { key: "sent", label: "ارسال‌شده" },
  { key: "scheduled", label: "زمان‌بندی‌شده", count: "scheduled" }, { key: "batches", label: "دسته‌ها", count: "batches_waiting" },
  { key: "review", label: "در انتظار بازبینی", count: "review" },
];
const fa = (n: number) => n.toLocaleString("fa-IR");

export default function SmsPage() {
  const qc = useQueryClient();
  const [folder, setFolder] = useState("inbox");
  const [lineId, setLineId] = useState("");
  const [unread, setUnread] = useState(false);
  const [text, setText] = useState("");
  const [number, setNumber] = useState<string | null>(null);
  const [dlg, setDlg] = useState(false);
  const [err, setErr] = useState("");
  const lines = useSmsLines();
  const counts = useSmsCounts();
  const list = useQuery<any>({
    queryKey: ["sms-messages", folder, lineId, unread], enabled: folder !== "batches", refetchInterval: 15_000,
    queryFn: () => api(`/sms/messages?folder=${folder}${lineId ? `&line_id=${lineId}` : ""}${unread ? "&unread=true" : ""}`),
  });
  const batches = useQuery<any>({ queryKey: ["sms-batches"], enabled: folder === "batches", queryFn: () => api("/sms/batches"), refetchInterval: 10_000 });
  const thread = useQuery<any>({ queryKey: ["sms-thread", number], enabled: !!number, queryFn: () => api(`/sms/threads?number=${number}`), refetchInterval: 10_000 });

  async function reply() {
    if (!number || !text.trim()) return;
    setErr("");
    try {
      await api("/sms/send", { method: "POST", json: { numbers: [number], body: text, confirm_long: true } });
      setText(""); qc.invalidateQueries({ queryKey: ["sms-thread", number] });
    } catch (e) { setErr(e instanceof ApiError ? e.message : "خطا"); }
  }
  async function cancel(id: string) {
    await api(`/sms/messages/${id}/cancel`, { method: "POST" });
    qc.invalidateQueries({ queryKey: ["sms-messages"] }); qc.invalidateQueries({ queryKey: ["sms-thread", number] });
  }

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h1 className="text-xl font-bold">پیامک</h1>
        <Button onClick={() => setDlg(true)}>پیامک جدید</Button>
      </div>
      <div className="grid gap-4 md:grid-cols-[13rem_1fr_1fr]">
        <nav aria-label="پوشه‌های پیامک" className="space-y-1">
          {FOLDERS.map((f) => (
            <button key={f.key} data-testid={`folder-${f.key}`} onClick={() => { setFolder(f.key); setNumber(null); }}
              className={cn("flex w-full items-center justify-between rounded-lg px-3 py-2 text-sm hover:bg-stone-100", folder === f.key && "bg-brand-soft font-medium text-brand")}>
              {f.label}{f.count && counts.data?.[f.count] > 0 && <Badge tone="brand">{fa(counts.data[f.count])}</Badge>}
            </button>
          ))}
          <Select aria-label="فیلتر خط" value={lineId} onChange={(e) => setLineId(e.target.value)} className="mt-3 w-full">
            <option value="">همه‌ی خط‌ها</option>
            {(lines.data?.items ?? []).map((l) => <option key={l.id} value={l.id}>{l.name}</option>)}
          </Select>
          {folder === "inbox" && <label className="flex items-center gap-2 pt-2 text-sm"><input type="checkbox" checked={unread} onChange={(e) => setUnread(e.target.checked)} /> فقط خوانده‌نشده</label>}
        </nav>

        <section aria-label="فهرست" className="space-y-1">
          {folder === "batches" ? (
            batches.data?.items?.length ? batches.data.items.map((b: any) => (
              <Link key={b.id} href={`/sms/batches/${b.id}`} data-testid="batch-row" className="block rounded-lg border p-3 hover:bg-stone-50">
                <div className="flex items-center justify-between"><b>{b.name}</b><Badge tone={BATCH_TONE[b.status]}>{b.status_label}</Badge></div>
                <p className="text-xs text-stone-500">{fa(b.total)} گیرنده · ارسال‌شده {fa(b.counts?.sent ?? 0)}</p>
              </Link>)) : <Empty title="دسته‌ای وجود ندارد" />
          ) : list.data?.items?.length ? list.data.items.map((m: any) => (
            <div key={m.id} data-testid="sms-row" onClick={() => setNumber(m.number)}
              className={cn("cursor-pointer rounded-lg border p-3 hover:bg-stone-50", m.direction === "in" && !m.read && "border-brand bg-brand-soft/30", number === m.number && "ring-1 ring-brand")}>
              <div className="flex items-center justify-between text-sm"><b>{m.name || m.number}</b><Badge tone={MSG_TONE[m.status]}>{m.status_label}</Badge></div>
              <p className="line-clamp-2 text-sm text-stone-600">{m.body}</p>
              {(folder === "scheduled" || folder === "review") && <button className="mt-1 text-xs text-red-600" onClick={(e) => { e.stopPropagation(); cancel(m.id); }}>لغو</button>}
            </div>)) : <Empty title="پیامی وجود ندارد" />}
        </section>

        <section aria-label="گفتگو" className="rounded-xl border p-3">
          {!number ? <Empty title="یک پیام را انتخاب کنید" /> : (
            <div className="flex h-full min-h-80 flex-col">
              <h2 className="mb-2 font-bold" dir="auto">{thread.data?.person?.name ?? number} <span className="text-xs font-normal text-stone-400" dir="ltr">{number}</span></h2>
              <div className="flex-1 space-y-2 overflow-y-auto">
                {(thread.data?.items ?? []).map((m: any) => (
                  <div key={m.id} className={cn("max-w-[85%] rounded-lg p-2 text-sm", m.direction === "in" ? "bg-stone-100" : "mr-auto bg-brand-soft")}>
                    <p>{m.body}</p>
                    <p className="mt-1 text-[10px] text-stone-500">{m.status_label}{m.error ? ` · ${m.error}` : ""}</p>
                    {m.actions?.length > 0 && <p className="text-[10px] text-stone-400">{m.actions.map((a: any) => a.action).join("، ")}</p>}
                  </div>))}
              </div>
              <div className="mt-2 flex gap-2">
                <Input aria-label="پاسخ" placeholder="پاسخ…" value={text} onChange={(e) => setText(e.target.value)} onKeyDown={(e) => e.key === "Enter" && reply()} />
                <Button onClick={reply} disabled={!text.trim()}>ارسال</Button>
              </div>
              {err && <p role="alert" className="mt-1 text-sm text-red-600">{err}</p>}
            </div>)}
        </section>
      </div>
      <SendDialog open={dlg} onClose={() => setDlg(false)} />
    </div>
  );
}
