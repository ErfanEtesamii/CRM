"use client";
// SMS inbox (SPEC 7.5): folders (ورودی / ارسال‌شده / زمان‌بندی‌شده / دسته‌ها / در انتظار بازبینی), line filter,
// all / unread, conversation view with a reply box.
import { useEffect, useState } from "react";
import Link from "next/link";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ApiError } from "@/lib/api";
import { useSmsCounts, useSmsLines, MSG_TONE, BATCH_TONE } from "@/lib/sms";
import { Glance, Num } from "@/components/ui";
import { Clock3, Inbox, MailOpen, MessageSquare, Send, ShieldCheck, XCircle } from "lucide-react";
import { Badge, Button, Empty, Input, Select, cn } from "@/components/ui";
import SendDialog from "@/components/sms/send-dialog";
import OrderSms from "@/components/sms/order-sms";
import { SegTabs } from "@/components/ui/seg-tabs";

const FOLDERS = [
  { key: "inbox", label: "ورودی", count: "inbox" }, { key: "sent", label: "ارسال‌شده" },
  { key: "scheduled", label: "زمان‌بندی‌شده", count: "scheduled" }, { key: "batches", label: "دسته‌ها", count: "batches_waiting" },
  { key: "review", label: "در انتظار بازبینی", count: "review" },
];
const fa = (n: number) => n.toLocaleString("fa-IR");

/** Two panels on one page: the CRM's own SMS, and the order-automation queue (only for those allowed to run it). */
export default function SmsPage() {
  const [tab, setTab] = useState("crm");
  useEffect(() => { if (new URLSearchParams(window.location.search).get("tab") === "orders") setTab("orders"); }, []);
  const allowed = useQuery({ queryKey: ["ordersync-sms-allowed"], queryFn: () => api("/ordersync/sms"), retry: false, staleTime: 300_000 });
  return (
    <div className="space-y-4">
      {allowed.data && <SegTabs value={tab} onChange={(k) => { setTab(k); window.history.replaceState(null, "", `?tab=${k}`); }}
        items={[{ key: "crm", label: "پیامک‌های CRM", icon: MessageSquare }, { key: "orders", label: "پیامک سفارش‌ها", icon: Send }]} />}
      {tab === "orders" ? <OrderSms /> : <CrmSms />}
    </div>
  );
}

function CrmSms() {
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
      <Glance title="پیامک" icon={MessageSquare} description="صندوق ورودی و ارسال، پیام‌های زمان‌بندی‌شده و دسته‌ها."
        actions={<Button onClick={() => setDlg(true)}><Send size={15} aria-hidden /> پیامک جدید</Button>}
        groups={counts.data ? [
          { caption: "امروز", tiles: [
            { label: "دریافت", value: <Num>{fa(counts.data.received_today ?? 0)}</Num>, icon: Inbox, tone: "info", zero: !counts.data.received_today },
            { label: "ارسال", value: <Num>{fa(counts.data.sent_today ?? 0)}</Num>, icon: Send, tone: "success", zero: !counts.data.sent_today, onClick: () => { setFolder("sent"); setNumber(null); }, selected: folder === "sent" },
            { label: "ناموفق", value: <Num>{fa(counts.data.failed_today ?? 0)}</Num>, icon: XCircle, tone: "danger", zero: !counts.data.failed_today },
          ] },
          { caption: "منتظر", tiles: [
            { label: "خوانده‌نشده", value: <Num>{fa(counts.data.inbox)}</Num>, icon: MailOpen, tone: "brand", zero: !counts.data.inbox, onClick: () => { setFolder("inbox"); setUnread(true); setNumber(null); }, selected: folder === "inbox" && unread },
            { label: "زمان‌بندی", value: <Num>{fa(counts.data.scheduled)}</Num>, icon: Clock3, tone: "info", zero: !counts.data.scheduled, onClick: () => { setFolder("scheduled"); setNumber(null); }, selected: folder === "scheduled" },
            { label: "تأیید دسته", value: <Num>{fa(counts.data.batches_waiting + counts.data.review)}</Num>, icon: ShieldCheck, tone: "warning", zero: !(counts.data.batches_waiting + counts.data.review), onClick: () => { setFolder(counts.data.batches_waiting ? "batches" : "review"); setNumber(null); } },
          ] },
        ] : []} />
      <div className="flex flex-wrap items-center gap-2">
        <nav aria-label="پوشه‌های پیامک" className="flex flex-wrap gap-1 rounded-lg border border-line bg-card p-1">
          {FOLDERS.map((f) => (
            <button key={f.key} data-testid={`folder-${f.key}`} onClick={() => { setFolder(f.key); setNumber(null); }}
              className={cn("flex min-h-8 items-center gap-2 rounded-md px-3 text-sm transition hover:bg-ov", folder === f.key && "bg-accent font-bold text-on-accent hover:bg-accent")}>
              {f.label}{f.count && counts.data?.[f.count] > 0 && <Badge tone="brand">{fa(counts.data[f.count])}</Badge>}
            </button>
          ))}
        </nav>
        <Select aria-label="فیلتر خط" value={lineId} onChange={(e) => setLineId(e.target.value)} className="w-44">
          <option value="">همه‌ی خط‌ها</option>
          {(lines.data?.items ?? []).map((l) => <option key={l.id} value={l.id}>{l.name}</option>)}
        </Select>
        {folder === "inbox" && <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={unread} onChange={(e) => setUnread(e.target.checked)} /> فقط خوانده‌نشده</label>}
      </div>
      <div className="grid gap-4 md:h-[calc(100vh-15rem)] md:min-h-[24rem] md:grid-cols-[minmax(18rem,26rem)_1fr]">
        <section aria-label="فهرست" className="space-y-2 overflow-y-auto md:pe-1">
          {folder === "batches" ? (
            batches.data?.items?.length ? batches.data.items.map((b: any) => (
              <Link key={b.id} href={`/sms/batches/${b.id}`} data-testid="batch-row" className="block rounded-lg border p-3 hover:bg-ov">
                <div className="flex items-center justify-between"><b>{b.name}</b><Badge tone={BATCH_TONE[b.status]}>{b.status_label}</Badge></div>
                <p className="text-xs text-hint">{fa(b.total)} گیرنده · ارسال‌شده {fa(b.counts?.sent ?? 0)}</p>
              </Link>)) : <Empty title="دسته‌ای وجود ندارد" />
          ) : list.data?.items?.length ? list.data.items.map((m: any) => (
            <div key={m.id} data-testid="sms-row" onClick={() => setNumber(m.number)}
              className={cn("cursor-pointer rounded-lg border p-3 hover:bg-ov", m.direction === "in" && !m.read && "border-brand bg-brand-soft", number === m.number && "ring-1 ring-accent")}>
              <div className="flex items-center justify-between text-sm"><b>{m.name || m.number}</b><Badge tone={MSG_TONE[m.status]}>{m.status_label}</Badge></div>
              <p className="line-clamp-2 text-sm text-hint">{m.body}</p>
              {(folder === "scheduled" || folder === "review") && <button className="mt-1 text-xs text-danger" onClick={(e) => { e.stopPropagation(); cancel(m.id); }}>لغو</button>}
            </div>)) : <Empty title="پیامی وجود ندارد" />}
        </section>

        <section aria-label="گفتگو" className="flex flex-col rounded-xl border border-line bg-card p-4 max-md:min-h-80">
          {!number ? <Empty title="یک پیام را انتخاب کنید" /> : (
            <div className="flex h-full min-h-0 flex-col">
              <h2 className="mb-2 font-bold" dir="auto">{thread.data?.person?.name ?? number} <span className="text-xs font-normal text-hint" dir="ltr">{number}</span></h2>
              <div className="flex-1 space-y-2 overflow-y-auto">
                {(thread.data?.items ?? []).map((m: any) => (
                  <div key={m.id} className={cn("max-w-[85%] rounded-lg p-2 text-sm", m.direction === "in" ? "bg-ov" : "mr-auto bg-brand-soft")}>
                    <p>{m.body}</p>
                    <p className="mt-1 text-[10px] text-hint">{m.status_label}{m.error ? ` · ${m.error}` : ""}</p>
                    {m.actions?.length > 0 && <p className="text-[10px] text-hint">{m.actions.map((a: any) => a.action).join("، ")}</p>}
                  </div>))}
              </div>
              <div className="mt-2 flex gap-2">
                <Input aria-label="پاسخ" placeholder="پاسخ…" value={text} onChange={(e) => setText(e.target.value)} onKeyDown={(e) => e.key === "Enter" && reply()} />
                <Button onClick={reply} disabled={!text.trim()}>ارسال</Button>
              </div>
              {err && <p role="alert" className="mt-1 text-sm text-danger">{err}</p>}
            </div>)}
        </section>
      </div>
      <SendDialog open={dlg} onClose={() => setDlg(false)} />
    </div>
  );
}
