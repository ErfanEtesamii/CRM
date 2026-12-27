"use client";
// Financial documents (SPEC 6.2.4): tabs «فاکتور / پیش‌فاکتور» and «پرداخت‌ها», counters, search by customer,
// financial filter (date, status, amount range, owner), rows with code, date, creator, deal, amount, payment status.
import { Suspense, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { CircleDollarSign, Clock3, FileText, ReceiptText, SlidersHorizontal, Wallet } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import { faDigits, money, toAsciiDigits } from "@/lib/fa";
import { isoToJ } from "@/lib/activities";
import { PAY_TONE, QUOTE_TONE } from "@/lib/billing";
import { useUsers } from "@/lib/pipelines";
import { Badge, Button, cn, Empty, Glance, Input, ListSkeleton, Num, SearchInput, Select, Tabs } from "@/components/ui";
import { DateField } from "@/components/activities/activity-form";
import { shortMoney } from "@/components/pipelines/board-glance";

const PAY_STATUS: Record<string, string> = { unpaid: "پرداخت نشده", partial: "پرداخت ناقص", paid: "پرداخت شده" };
const TH = "whitespace-nowrap p-3 font-bold";

function Chip({ on, onClick, children, testid }: { on: boolean; onClick: () => void; children: React.ReactNode; testid?: string }) {
  return <button onClick={onClick} aria-pressed={on} data-testid={testid} className={cn("rounded-full border px-4 py-1.5 text-sm font-medium transition", on ? "border-brand bg-brand-soft text-brand shadow-sm" : "border-line bg-card text-hint hover:bg-ov hover:text-text")}>{children}</button>;
}
const TableWrap = ({ children }: { children: React.ReactNode }) => <div className="overflow-x-auto rounded-2xl border border-line bg-card shadow-sm">{children}</div>;

function Page() {
  const sp = useSearchParams();
  const [tab, setTab] = useState<"documents" | "payments">(sp.get("tab") === "payments" ? "payments" : "documents");
  const tabs = <Tabs value={tab} onChange={setTab} items={[{ key: "documents", label: "فاکتور و پیش‌فاکتور" }, { key: "payments", label: "پرداخت‌ها" }]} />;
  return (
    <div className="space-y-4">
      {tab === "documents" ? <Documents tabs={tabs} /> : <Payments initialPending={sp.get("status") === "pending"} tabs={tabs} />}
    </div>
  );
}
export default function FinancePage() { return <Suspense><Page /></Suspense>; }

function Documents({ tabs }: { tabs: React.ReactNode }) {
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
  const items: any[] = list.data?.items ?? [];
  const statuses = { ...(list.data?.statuses?.quote ?? {}), ...(list.data?.statuses?.invoice ?? {}) };
  const sum = items.reduce((a, d) => a + (d.total ?? 0), 0);
  const paid = items.filter((d) => d.payment_status === "paid").length;
  const open = items.filter((d) => d.payment_status === "unpaid" || d.payment_status === "partial").length;
  return (
    <div className="space-y-4">
      <Glance title="صورت‌های مالی" description="پیش‌فاکتور، فاکتور و پرداخت؛ وضعیت هر سند در یک نگاه." icon={ReceiptText} range={tabs}
        groups={[{ caption: "اسناد فهرست", tiles: [
          { label: "سند", value: <Num>{faDigits(items.length)}</Num>, icon: ReceiptText, tone: "brand", zero: items.length === 0 },
          { label: "جمع مبلغ", value: shortMoney(sum).split(" ").slice(0, -1).join(" ") || "۰", hint: shortMoney(sum).split(" ").slice(-1)[0], icon: Wallet, tone: "info", zero: sum === 0 },
          { label: "پرداخت‌شده", value: <Num>{faDigits(paid)}</Num>, icon: CircleDollarSign, tone: "success", zero: paid === 0 },
          { label: "منتظر پرداخت", value: <Num>{faDigits(open)}</Num>, icon: Clock3, tone: "warning", zero: open === 0 },
        ] }]} />

      <div className="space-y-3 rounded-2xl border border-line bg-card p-3 shadow-sm">
        <div className="flex flex-wrap items-center gap-2">
          {([["", "همه", c?.all], ["invoice", "فاکتور", c?.invoice], ["quote", "پیش‌فاکتور", c?.quote]] as const).map(([k, l, cnt]) => (
            <Chip key={k} on={kind === k} onClick={() => setKind(k)} testid={`count-${k || "all"}`}>{l} ({faDigits(cnt ?? 0)})</Chip>))}
          <span className="mx-1 hidden h-6 w-px bg-line sm:block" aria-hidden />
          <SearchInput className="w-full sm:w-64" value={q} onChange={(e) => setQ(e.target.value)} onClear={() => setQ("")} placeholder="جستجوی نام مشتری یا شماره…" aria-label="جستجوی سند" />
          <Select value={status} onChange={(e) => setStatus(e.target.value)} aria-label="وضعیت سند"><option value="">همه وضعیت‌ها</option>{Object.entries(statuses).map(([k, v]) => <option key={k} value={k}>{v as string}</option>)}</Select>
          <Select value={owner} onChange={(e) => setOwner(e.target.value)} aria-label="مسئول"><option value="">همه مسئول‌ها</option>{(users.data ?? []).map((u) => <option key={u.id} value={u.id}>{u.full_name}{u.deleted_at ? " (حذف‌شده)" : ""}</option>)}</Select>
        </div>
        <details className="group rounded-xl bg-ov p-3 text-sm"><summary className="flex cursor-pointer list-none items-center gap-2 font-medium"><SlidersHorizontal size={16} aria-hidden />فیلتر مالی (تاریخ و مبلغ)<span className="ms-auto text-xs text-hint group-open:hidden">باز کردن</span></summary>
          <div className="mt-3 flex flex-wrap items-center gap-2">
            <span className="text-hint">از</span><DateField value={from || ""} onChange={setFrom} /><span className="text-hint">تا</span><DateField value={to || ""} onChange={setTo} />
            <Input className="w-40" placeholder="حداقل مبلغ" value={min} onChange={(e) => setMin(e.target.value)} aria-label="حداقل مبلغ" />
            <Input className="w-40" placeholder="حداکثر مبلغ" value={max} onChange={(e) => setMax(e.target.value)} aria-label="حداکثر مبلغ" />
            <Button variant="ghost" onClick={() => { setFrom(""); setTo(""); setMin(""); setMax(""); }}>پاک‌کردن</Button>
          </div></details>
      </div>

      {list.isLoading ? <ListSkeleton rows={5} /> : list.data && items.length === 0 ? <div className="rounded-2xl border border-dashed border-line"><Empty icon={<FileText size={22} />} title="سندی پیدا نشد" hint="فیلترها را کم کنید یا از داخل یک معامله پیش‌فاکتور بسازید." /></div> : (
        <TableWrap><table className="w-full text-sm" data-testid="finance-table">
          <thead className="bg-card2 text-right text-xs text-hint"><tr><th className={TH}>کد</th><th className={TH}>نوع</th><th className={TH}>تاریخ</th><th className={TH}>ایجادکننده</th><th className={TH}>معامله</th><th className={TH}>مشتری</th><th className={TH}>مبلغ</th><th className={TH}>وضعیت</th><th className={TH}>پرداخت</th><th className={TH}></th></tr></thead>
          <tbody>
            {items.map((d: any) => (
              <tr key={d.kind + d.id} className="border-t border-line transition hover:bg-ov" data-testid="finance-row">
                <td className="p-3 font-extrabold"><Num>{faDigits(d.number)}</Num>{d.version > 1 && <span className="ms-1 text-xs font-normal text-hint">(نسخه {faDigits(d.version)})</span>}</td>
                <td className="p-3"><Badge tone={d.kind === "quote" ? "info" : "brand"}>{d.kind === "quote" ? "پیش‌فاکتور" : "فاکتور"}</Badge></td>
                <td className="p-3 text-hint"><Num>{isoToJ(d.issue_date)}</Num></td><td className="p-3">{d.creator ?? "—"}</td>
                <td className="p-3">{d.item ? <Link href={`/deals/${d.item.id}`} className="font-medium text-brand hover:underline"><Num>{faDigits(d.item.number)}</Num></Link> : "—"}</td>
                <td className="p-3 font-medium">{d.company ?? d.person ?? "—"}</td>
                <td className="p-3 font-extrabold">{d.total === null ? "—" : <Num>{money(d.total)}</Num>}</td>
                <td className="p-3"><Badge tone={QUOTE_TONE[d.status]} dot>{d.status_label}</Badge></td>
                <td className="p-3">{d.payment_status ? <Badge tone={d.payment_status === "paid" ? "green" : d.payment_status === "partial" ? "amber" : "stone"} dot>{PAY_STATUS[d.payment_status]}</Badge> : "—"}</td>
                <td className="p-3"><Link href={`/finance/${d.kind === "quote" ? "quotes" : "invoices"}/${d.id}`} className="inline-flex min-h-8 items-center rounded-md border border-line px-3 text-xs font-bold text-brand transition hover:bg-brand-soft">مشاهده</Link></td>
              </tr>
            ))}
          </tbody>
        </table></TableWrap>
      )}
    </div>
  );
}

function Payments({ initialPending, tabs }: { initialPending: boolean; tabs: React.ReactNode }) {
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
  const items: any[] = list.data?.items ?? [];
  const cnt = (f: (p: any) => boolean) => items.filter(f).length;
  return (
    <div className="space-y-4">
      <Glance title="صورت‌های مالی" description="پیش‌فاکتور، فاکتور و پرداخت؛ وضعیت هر سند در یک نگاه." icon={Wallet} range={tabs}
        groups={[{ caption: "پرداخت‌های فهرست", tiles: [
          { label: "پرداخت", value: <Num>{faDigits(items.length)}</Num>, icon: Wallet, tone: "brand", zero: items.length === 0 },
          { label: "منتظر تأیید", value: <Num>{faDigits(cnt((p) => p.pending_approval))}</Num>, icon: Clock3, tone: "warning", zero: cnt((p) => p.pending_approval) === 0, onClick: () => setStatus("pending"), selected: status === "pending" },
          { label: "عقب‌افتاده", value: <Num>{faDigits(cnt((p) => p.status === "overdue"))}</Num>, icon: Clock3, tone: "danger", zero: cnt((p) => p.status === "overdue") === 0, onClick: () => setStatus("overdue"), selected: status === "overdue" },
          { label: "پرداخت‌شده", value: <Num>{faDigits(cnt((p) => p.status === "paid"))}</Num>, icon: CircleDollarSign, tone: "success", zero: cnt((p) => p.status === "paid") === 0, onClick: () => setStatus("paid"), selected: status === "paid" },
        ] }]} />
      <div className="flex flex-wrap gap-2 rounded-2xl border border-line bg-card p-3 shadow-sm">
        {[["", "همه"], ["pending", "در انتظار تأیید"], ["scheduled", "برنامه‌ریزی‌شده"], ["overdue", "عقب‌افتاده"], ["paid", "پرداخت‌شده"], ["bounced", "برگشتی"]].map(([k, l]) => <Chip key={k} on={status === k} onClick={() => setStatus(k)}>{l}</Chip>)}
      </div>
      {err && <p role="alert" className="rounded-lg bg-danger-soft px-4 py-3 text-sm text-danger">{err}</p>}
      {list.isLoading ? <ListSkeleton rows={4} /> : list.data && items.length === 0 ? <div className="rounded-2xl border border-dashed border-line"><Empty icon={<Wallet size={22} />} title="پرداختی پیدا نشد" /></div> : (
        <TableWrap><table className="w-full text-sm" data-testid="payments-table">
          <thead className="bg-card2 text-right text-xs text-hint"><tr><th className={TH}>معامله</th><th className={TH}>قسط</th><th className={TH}>مبلغ</th><th className={TH}>سررسید</th><th className={TH}>وضعیت</th><th className={TH}>روش</th><th className={TH}></th></tr></thead>
          <tbody>
            {items.map((p: any) => (
              <tr key={p.id} className="border-t border-line transition hover:bg-ov" data-testid="payment-line">
                <td className="p-3">{p.item ? <Link href={`/deals/${p.item.id}`} className="font-medium text-brand hover:underline">{p.item.title}</Link> : "—"}</td>
                <td className="p-3">{p.installment_no === 0 ? "پیش‌پرداخت" : p.installment_no ? faDigits(p.installment_no) : "—"}</td>
                <td className="p-3 font-extrabold"><Num>{money(p.amount)}</Num></td><td className="p-3 text-hint"><Num>{p.due_date ? isoToJ(p.due_date) : "—"}</Num></td>
                <td className="p-3"><Badge tone={PAY_TONE[p.status]} dot>{p.pending_approval ? "در انتظار تأیید" : labels[p.status]}</Badge></td>
                <td className="p-3">{p.method ?? "—"}</td>
                <td className="p-3">{p.pending_approval && <Button size="sm" onClick={() => approve(p.id)}>تأیید</Button>}</td>
              </tr>
            ))}
          </tbody>
        </table></TableWrap>
      )}
    </div>
  );
}
