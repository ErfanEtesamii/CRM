"use client";
// Payments panel on a deal (SPEC 6.2.5): payment status badge, «ایجاد یک پرداخت معادل مبلغ معامله»,
// the multi-step wizard (count, first due date, interval, equal or custom amounts, down payment),
// installment rows with status and «ثبت پرداخت» (needs approval permission or waits in the queue).
import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ApiError } from "@/lib/api";
import { faDigits, money } from "@/lib/fa";
import { addDays, isoToJ, todayIso } from "@/lib/activities";
import { PAY_TONE } from "@/lib/billing";
import { Badge, Button, Input, Label, Select } from "@/components/ui";
import { DateField } from "@/components/activities/activity-form";
import WideModal from "./wide-modal";

const PAY_STATUS: Record<string, string> = { unpaid: "پرداخت نشده", partial: "پرداخت ناقص", paid: "پرداخت شده" };

export function useItemFinance(itemId: string) {
  return useQuery({ queryKey: ["item-finance", itemId], queryFn: () => api<any>(`/items/${itemId}/finance`) });
}

export default function PaymentsPanel({ it, onChanged }: { it: any; onChanged: () => void }) {
  const qc = useQueryClient();
  const fin = useItemFinance(it.id);
  const [wizard, setWizard] = useState(false);
  const [paying, setPaying] = useState<any>(null);
  const [err, setErr] = useState<string | null>(null);
  const refresh = () => { qc.invalidateQueries({ queryKey: ["item-finance", it.id] }); onChanged(); };
  const run = async (fn: () => Promise<unknown>) => { setErr(null); try { await fn(); refresh(); } catch (e) { setErr(e instanceof ApiError ? e.message : "خطا"); } };
  const f = fin.data;
  const pays: any[] = f?.payments ?? [];
  return (
    <div className="space-y-2 text-sm" data-testid="payments-panel">
      <div className="flex items-center justify-between">
        <p className="font-medium">پرداخت‌ها</p>
        <Badge tone={it.payment_status === "paid" ? "green" : it.payment_status === "partial" ? "amber" : "stone"}>{PAY_STATUS[it.payment_status] ?? it.payment_status}</Badge>
      </div>
      {f && <p className="text-xs text-stone-500">پرداخت‌شده: {money(f.paid_total)} از {money(f.amount)}</p>}
      {err && <p role="alert" className="rounded bg-red-50 p-2 text-xs text-red-700">{err}</p>}
      {pays.length === 0 && (
        <>
          <Button variant="outline" className="w-full" disabled={!it.amount} onClick={() => run(() => api(`/items/${it.id}/payment-full`, { method: "POST" }))}>ایجاد یک پرداخت معادل مبلغ معامله</Button>
          <Button variant="outline" className="w-full" disabled={!it.amount} onClick={() => setWizard(true)}>ایجاد پرداخت چند مرحله‌ای</Button>
        </>
      )}
      <ul className="space-y-1">
        {pays.map((p) => (
          <li key={p.id} data-testid="payment-row" className="flex flex-wrap items-center gap-2 rounded-lg border p-2">
            <span className="w-8 text-xs text-stone-400">{p.installment_no === 0 ? "پیش" : p.installment_no ? faDigits(p.installment_no) : "—"}</span>
            <span className="font-medium">{money(p.amount)}</span>
            <span className="text-xs text-stone-500">{p.due_date ? isoToJ(p.due_date) : ""}</span>
            <Badge tone={PAY_TONE[p.status]}>{p.pending_approval ? "در انتظار تأیید" : p.status_label}</Badge>
            <span className="mr-auto flex gap-1">
              {["scheduled", "overdue"].includes(p.status) && !p.pending_approval && <Button className="px-2 py-1 text-xs" onClick={() => setPaying(p)}>ثبت پرداخت</Button>}
              {p.pending_approval && f?.can_approve && <Button className="px-2 py-1 text-xs" onClick={() => run(() => api(`/payments/${p.id}/approve`, { method: "POST" }))}>تأیید</Button>}
              {["scheduled", "overdue"].includes(p.status) && <Button variant="ghost" className="px-2 py-1 text-xs" onClick={() => run(() => api(`/payments/${p.id}/cancel`, { method: "POST" }))}>لغو</Button>}
              {p.status === "paid" && f?.can_approve && <Button variant="ghost" className="px-2 py-1 text-xs" onClick={() => run(() => api(`/payments/${p.id}/bounce`, { method: "POST" }))}>برگشت</Button>}
            </span>
          </li>
        ))}
      </ul>
      {pays.length > 0 && <Button variant="ghost" className="w-full text-xs" onClick={() => setWizard(true)}>افزودن قسط / پرداخت تازه</Button>}
      {wizard && <Wizard it={it} existing={pays.length > 0} onClose={() => setWizard(false)} onDone={() => { setWizard(false); refresh(); }} />}
      {paying && <PayDialog p={paying} methods={f?.methods ?? {}} onClose={() => setPaying(null)} onDone={() => { setPaying(null); refresh(); }} />}
    </div>
  );
}

function PayDialog({ p, methods, onClose, onDone }: { p: any; methods: Record<string, string>; onClose: () => void; onDone: () => void }) {
  const [method, setMethod] = useState("card_to_card");
  const [ref, setRef] = useState("");
  const [cheque, setCheque] = useState("");
  const [err, setErr] = useState<string | null>(null);
  return (
    <WideModal title="ثبت پرداخت" size="lg" onClose={onClose}>
      <div className="space-y-3 text-sm">
        <p>مبلغ: {money(p.amount)}</p>
        <div><Label>روش پرداخت</Label><Select value={method} onChange={(e) => setMethod(e.target.value)} aria-label="روش پرداخت" className="w-full">{Object.entries(methods).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select></div>
        <div><Label>شماره پیگیری</Label><Input value={ref} onChange={(e) => setRef(e.target.value)} aria-label="شماره پیگیری" /></div>
        {method === "cheque" && <div><Label>شماره چک</Label><Input value={cheque} onChange={(e) => setCheque(e.target.value)} aria-label="شماره چک" /></div>}
        <p className="text-xs text-stone-500">اگر مجوز «تأیید پرداخت‌ها» ندارید، پرداخت در صف تأیید می‌ماند.</p>
        {err && <p role="alert" className="text-red-600">{err}</p>}
        <div className="flex justify-end gap-2"><Button variant="ghost" onClick={onClose}>انصراف</Button>
          <Button onClick={async () => { try { await api(`/payments/${p.id}/pay`, { method: "POST", json: { method, reference: ref || null, cheque_no: cheque || null } }); onDone(); } catch (e) { setErr(e instanceof ApiError ? e.message : "خطا"); } }}>ثبت</Button></div>
      </div>
    </WideModal>
  );
}

function Wizard({ it, existing, onClose, onDone }: { it: any; existing: boolean; onClose: () => void; onDone: () => void }) {
  const [count, setCount] = useState(3);
  const [first, setFirst] = useState(addDays(todayIso(), 30));
  const [interval, setIntervalDays] = useState(30);
  const [down, setDown] = useState(0);
  const [custom, setCustom] = useState(false);
  const [amounts, setAmounts] = useState<string[]>([]);
  const [err, setErr] = useState<string | null>(null);
  const rest = it.amount - down;
  const equal = Array.from({ length: count }, (_, i) => Math.floor(rest / count) + (i === count - 1 ? rest - Math.floor(rest / count) * count : 0));
  const cust = Array.from({ length: count }, (_, i) => Number((amounts[i] ?? "").replace(/\D/g, "")) || 0);
  const shown = custom ? cust : equal;
  const sum = shown.reduce((a, b) => a + b, 0);
  return (
    <WideModal title="پرداخت چند مرحله‌ای" size="lg" onClose={onClose}>
      <div className="space-y-3 text-sm">
        <p>مبلغ معامله: <b>{money(it.amount)}</b></p>
        <div className="flex flex-wrap items-center gap-2">
          <Label>تعداد اقساط</Label><Input className="w-16" value={count} onChange={(e) => setCount(Math.min(Math.max(Number(e.target.value.replace(/\D/g, "")) || 1, 1), 60))} aria-label="تعداد اقساط" />
          <Label>اولین سررسید</Label><DateField value={first} onChange={setFirst} />
          <Label>فاصله (روز)</Label><Input className="w-16" value={interval} onChange={(e) => setIntervalDays(Number(e.target.value.replace(/\D/g, "")) || 1)} aria-label="فاصله اقساط" />
        </div>
        <div className="flex items-center gap-2"><Label>پیش‌پرداخت (اختیاری)</Label><Input className="w-40" value={down} onChange={(e) => setDown(Number(e.target.value.replace(/\D/g, "")) || 0)} aria-label="پیش‌پرداخت" /></div>
        <label className="flex items-center gap-2"><input type="checkbox" checked={custom} onChange={(e) => setCustom(e.target.checked)} aria-label="مبلغ‌ها دلخواه" /> مبلغ هر قسط را خودم وارد می‌کنم</label>
        <ul className="space-y-1">
          {shown.map((a, i) => (
            <li key={i} className="flex items-center gap-2"><span className="w-16 text-xs text-stone-500">قسط {faDigits(i + 1)}</span>
              {custom ? <Input className="w-40 py-1" value={amounts[i] ?? ""} onChange={(e) => { const x = [...amounts]; x[i] = e.target.value; setAmounts(x); }} aria-label={`مبلغ قسط ${i + 1}`} /> : <span>{money(a)}</span>}
              <span className="text-xs text-stone-400">{isoToJ(addDays(first, interval * i))}</span></li>
          ))}
        </ul>
        {custom && sum !== rest && <p className="text-xs text-amber-700">جمع اقساط {money(sum)} با مبلغ باقی‌مانده {money(rest)} برابر نیست.</p>}
        {existing && <p className="text-xs text-amber-700">این معامله پرداخت ثبت‌شده دارد؛ ابتدا آن‌ها را لغو کنید.</p>}
        {err && <p role="alert" className="text-red-600">{err}</p>}
        <div className="flex justify-end gap-2"><Button variant="ghost" onClick={onClose}>انصراف</Button>
          <Button disabled={custom && sum !== rest} onClick={async () => {
            try { await api(`/items/${it.id}/payment-schedule`, { method: "POST", json: { count, first_due: first, interval_days: interval, down_payment: down, down_payment_due: down ? todayIso() : null, amounts: custom ? cust : null } }); onDone(); }
            catch (e) { setErr(e instanceof ApiError ? e.message : "خطا"); }
          }}>ساخت برنامه‌ی پرداخت</Button></div>
      </div>
    </WideModal>
  );
}
