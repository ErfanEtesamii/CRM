"use client";
// Financial documents (SPEC 6.2.4): tabs «فاکتور / پیش‌فاکتور» and «پرداخت‌ها», counters, search by customer,
// financial filter (date, status, amount range, owner), rows with code, date, creator, deal, amount, payment status.
import { Suspense, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ApiError } from "@/lib/api";
import { faDigits, money, toAsciiDigits } from "@/lib/fa";
import { isoToJ } from "@/lib/activities";
import { PAY_TONE, QUOTE_TONE } from "@/lib/billing";
import { useUsers } from "@/lib/pipelines";
import { Badge, Button, cn, Empty, Input, Select } from "@/components/ui";
import { DateField } from "@/components/activities/activity-form";

const PAY_STATUS: Record<string, string> = { unpaid: "پرداخت نشده", partial: "پرداخت ناقص", paid: "پرداخت شده" };

function Page() {
  const sp = useSearchParams();
  const [tab, setTab] = useState<"documents" | "payments">(sp.get("tab") === "payments" ? "payments" : "documents");
  return (
    <div className="space-y-4">
      <h1 className="text-xl font-bold">صورت‌های مالی</h1>
      <div role="tablist" className="flex gap-1 text-sm">
        {([["documents", "فاکتور و پیش‌فاکتور"], ["payments", "پرداخت‌ها"]] as const).map(([k, l]) => (
          <button key={k} role="tab" aria-selected={tab === k} onClick={() => setTab(k)} className={cn("rounded-lg px-3 py-1.5", tab === k ? "bg-brand-soft text-brand" : "text-stone-500")}>{l}</button>
        ))}
      </div>
      {tab === "documents" ? <Documents /> : <Payments initialPending={sp.get("status") === "pending"} />}
    </div>
  );
}
export default function FinancePage() { return <Suspense><Page /></Suspense>; }

function Documents() {
  const users = useUsers();
  const [kind, setKind] = useState("");
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("");
  const [owner, setOwner] = useState("");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [min, setMin] = useState("");
  const [max, setMax] = useState("");
  const params = new URLSearchParams();
  if (kind) params.set("kind", kind);
  if (q.trim()) params.set("q", q.trim());
  if (status) params.set("status", status);
  if (owner) params.set("owner_id", owner);
  if (from) params.set("date_from", from);
  if (to) params.set("date_to", to);
  const n = (v: string) => toAsciiDigits(v).replace(/\D/g, "");
  if (n(min)) params.set("min_amount", n(min));
  if (n(max)) params.set("max_amount", n(max));
  const list = useQuery({ queryKey: ["finance-docs", params.toString()], queryFn: () => api<any>(`/finance/documents?${params}`) });
  const c = list.data?.counts;
  const statuses = { ...(list.data?.statuses?.quote ?? {}), ...(list.data?.statuses?.invoice ?? {}) };
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2 text-sm">
        {([["", "همه", c?.all], ["invoice", "فاکتور", c?.invoice], ["quote", "پیش‌فاکتور", c?.quote]] as const).map(([k, l, cnt]) => (
          <button key={k} onClick={() => setKind(k)} aria-pressed={kind === k} data-testid={`count-${k || "all"}`} className={cn("rounded-full border px-3 py-1", kind === k && "border-brand bg-brand-soft text-brand")}>{l} ({faDigits(cnt ?? 0)})</button>
        ))}
        <Input className="w-56" value={q} onChange={(e) => setQ(e.target.value)} placeholder="جستجوی نام مشتری یا شماره…" aria-label="جستجوی سند" />
        <Select value={status} onChange={(e) => setStatus(e.target.value)} aria-label="وضعیت سند"><option value="">همه وضعیت‌ها</option>{Object.entries(statuses).map(([k, v]) => <option key={k} value={k}>{v as string}</option>)}</Select>
        <Select value={owner} onChange={(e) => setOwner(e.target.value)} aria-label="مسئول"><option value="">همه مسئول‌ها</option>{(users.data ?? []).map((u) => <option key={u.id} value={u.id}>{u.full_name}</option>)}</Select>
      </div>
      <details className="rounded-lg border p-2 text-sm"><summary className="cursor-pointer">فیلتر مالی (تاریخ و مبلغ)</summary>
        <div className="mt-2 flex flex-wrap items-center gap-2">
          از <DateField value={from || ""} onChange={setFrom} /> تا <DateField value={to || ""} onChange={setTo} />
          <Input className="w-36" placeholder="حداقل مبلغ" value={min} onChange={(e) => setMin(e.target.value)} aria-label="حداقل مبلغ" />
          <Input className="w-36" placeholder="حداکثر مبلغ" value={max} onChange={(e) => setMax(e.target.value)} aria-label="حداکثر مبلغ" />
          <Button variant="ghost" onClick={() => { setFrom(""); setTo(""); setMin(""); setMax(""); }}>پاک‌کردن</Button>
        </div></details>
      {list.data && list.data.items.length === 0 ? <Empty title="سندی پیدا نشد" /> : (
        <table className="w-full text-sm" data-testid="finance-table">
          <thead><tr className="border-b text-right text-xs text-stone-500"><th className="p-2">کد</th><th>نوع</th><th>تاریخ</th><th>ایجادکننده</th><th>معامله</th><th>مشتری</th><th>مبلغ</th><th>وضعیت</th><th>پرداخت</th><th></th></tr></thead>
          <tbody>
            {list.data?.items.map((d: any) => (
              <tr key={d.kind + d.id} className="border-b" data-testid="finance-row">
                <td className="p-2 font-medium">{faDigits(d.number)}{d.version > 1 ? ` (${faDigits(d.version)})` : ""}</td>
                <td>{d.kind === "quote" ? "پیش‌فاکتور" : "فاکتور"}</td>
                <td>{isoToJ(d.issue_date)}</td><td>{d.creator ?? "—"}</td>
                <td>{d.item ? <Link href={`/deals/${d.item.id}`} className="text-brand hover:underline">{faDigits(d.item.number)}</Link> : "—"}</td>
                <td>{d.company ?? d.person ?? "—"}</td>
                <td>{d.total === null ? "—" : money(d.total)}</td>
                <td><Badge tone={QUOTE_TONE[d.status]}>{d.status_label}</Badge></td>
                <td>{d.payment_status ? <Badge tone={d.payment_status === "paid" ? "green" : d.payment_status === "partial" ? "amber" : "stone"}>{PAY_STATUS[d.payment_status]}</Badge> : "—"}</td>
                <td><Link href={`/finance/${d.kind === "quote" ? "quotes" : "invoices"}/${d.id}`} className="text-brand hover:underline">مشاهده</Link></td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}

function Payments({ initialPending }: { initialPending: boolean }) {
  const qc = useQueryClient();
  const [status, setStatus] = useState(initialPending ? "pending" : "");
  const [err, setErr] = useState<string | null>(null);
  const path = status === "pending" ? "/payments?pending=true" : `/payments${status ? `?status=${status}` : ""}`;
  const list = useQuery({ queryKey: ["finance-pay", status], queryFn: () => api<any>(path) });
  const labels: Record<string, string> = { scheduled: "برنامه‌ریزی‌شده", paid: "پرداخت‌شده", overdue: "عقب‌افتاده", bounced: "برگشتی", cancelled: "لغوشده" };
  async function approve(id: string) {
    setErr(null);
    try { await api(`/payments/${id}/approve`, { method: "POST" }); qc.invalidateQueries({ queryKey: ["finance-pay"] }); } catch (e) { setErr(e instanceof ApiError ? e.message : "خطا"); }
  }
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap gap-2 text-sm">
        {[["", "همه"], ["pending", "در انتظار تأیید"], ["scheduled", "برنامه‌ریزی‌شده"], ["overdue", "عقب‌افتاده"], ["paid", "پرداخت‌شده"], ["bounced", "برگشتی"]].map(([k, l]) => (
          <button key={k} onClick={() => setStatus(k)} aria-pressed={status === k} className={cn("rounded-full border px-3 py-1", status === k && "border-brand bg-brand-soft text-brand")}>{l}</button>
        ))}
      </div>
      {err && <p role="alert" className="text-sm text-red-600">{err}</p>}
      {list.data && list.data.items.length === 0 ? <Empty title="پرداختی پیدا نشد" /> : (
        <table className="w-full text-sm" data-testid="payments-table">
          <thead><tr className="border-b text-right text-xs text-stone-500"><th className="p-2">معامله</th><th>قسط</th><th>مبلغ</th><th>سررسید</th><th>وضعیت</th><th>روش</th><th></th></tr></thead>
          <tbody>
            {list.data?.items.map((p: any) => (
              <tr key={p.id} className="border-b" data-testid="payment-line">
                <td className="p-2">{p.item ? <Link href={`/deals/${p.item.id}`} className="text-brand hover:underline">{p.item.title}</Link> : "—"}</td>
                <td>{p.installment_no === 0 ? "پیش‌پرداخت" : p.installment_no ? faDigits(p.installment_no) : "—"}</td>
                <td>{money(p.amount)}</td><td>{p.due_date ? isoToJ(p.due_date) : "—"}</td>
                <td><Badge tone={PAY_TONE[p.status]}>{p.pending_approval ? "در انتظار تأیید" : labels[p.status]}</Badge></td>
                <td>{p.method ?? "—"}</td>
                <td>{p.pending_approval && <Button className="px-2 py-1 text-xs" onClick={() => approve(p.id)}>تأیید</Button>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
