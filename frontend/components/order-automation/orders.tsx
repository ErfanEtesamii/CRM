"use client";
// Order list: search and filters, bulk stage change and SMS, Excel export, manual order entry.
import { useEffect, useState } from "react";
import Link from "next/link";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, MessageSquare, Plus, Trash2 } from "lucide-react";
import { api } from "@/lib/api";
import { faDigits, money, toAsciiDigits } from "@/lib/fa";
import { jDateTime } from "@/lib/jalali";
import { Badge, Button, Card, Empty, Input, ListSkeleton, Modal, SearchInput, Select, useToast } from "@/components/ui";
import SendDialog from "@/components/sms/send-dialog";
import { SOURCE_COLORS, SourceDot, Text } from "./shared";

const STATUS: Record<string, [string, "info" | "success" | "danger"]> = { open: ["جاری", "info"], won: ["موفق", "success"], lost: ["ناموفق", "danger"] };
const SOURCE_NAMES: Record<string, string> = {
  farazhonar: "سایت", digikala: "دیجی‌کالا", digikala2: "دیجی‌کالا (فروشگاه دوم)", digikala_warehouse: "انبار دیجی‌کالا",
  snappshop: "اسنپ‌شاپ", snappshop2: "اسنپ‌شاپ (حساب دوم)", basalam: "باسلام", tapsishop: "تپسی‌شاپ", manual: "ثبت دستی",
};

/** Spreadsheet programs run cells that start with = + - @ as formulas; prefix those with a quote. */
const cell = (v: unknown) => { const s = String(v ?? ""); return `"${(/^[=+\-@\t]/.test(s) ? `'${s}` : s).replace(/"/g, '""')}"`; };

function ManualOrder({ open, onClose, onDone }: { open: boolean; onClose: () => void; onDone: () => void }) {
  const toast = useToast();
  const empty = { title: "", quantity: "1", unit_price: "" };
  const [c, setC] = useState({ name: "", phone: "", city: "", address: "" });
  const [items, setItems] = useState([empty]);
  const [busy, setBusy] = useState(false);
  const num = (v: string) => Number(toAsciiDigits(v).replace(/[^\d.]/g, "")) || 0;
  const total = items.reduce((s, i) => s + num(i.quantity) * num(i.unit_price), 0);
  const item = (i: number, patch: Partial<typeof empty>) => setItems(items.map((x, j) => (j === i ? { ...x, ...patch } : x)));
  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      const out = await api("/ordersync/orders/manual", { method: "POST", json: { customer: c, price_unit: "toman",
        items: items.filter((i) => i.title.trim()).map((i) => ({ title: i.title.trim(), quantity: num(i.quantity) || 1, unit_price: Math.round(num(i.unit_price)) })) } });
      toast.success(`سفارش ${faDigits(out.number)} ثبت شد`);
      setC({ name: "", phone: "", city: "", address: "" }); setItems([empty]); onDone(); onClose();
    } catch (err) { toast.error((err as Error).message); } finally { setBusy(false); }
  }
  return (
    <Modal open={open} onClose={onClose} title="ثبت سفارش دستی" size="lg">
      <form onSubmit={submit} className="space-y-4">
        <p className="text-sm text-hint">برای سفارش تلفنی، اینستاگرام یا حضوری. مثل بقیه‌ی سفارش‌ها با فعالیت‌های پیگیری ثبت می‌شود.</p>
        <div className="grid gap-3 sm:grid-cols-3">
          <Text rtl label="نام مشتری" value={c.name} onChange={(name) => setC({ ...c, name })} />
          <Text label="موبایل" value={c.phone} onChange={(phone) => setC({ ...c, phone })} />
          <Text rtl label="شهر" value={c.city} onChange={(city) => setC({ ...c, city })} />
        </div>
        <Text rtl label="نشانی" value={c.address} onChange={(address) => setC({ ...c, address })} />
        <div className="space-y-2">
          {items.map((it, i) => (
            <div key={i} className="grid grid-cols-[minmax(0,1fr)_4.5rem_8rem_auto] gap-2">
              <Input aria-label={`نام کالا ${i + 1}`} placeholder="نام کالا" value={it.title} onChange={(e) => item(i, { title: e.target.value })} required={i === 0} />
              <Input aria-label={`تعداد ${i + 1}`} inputMode="numeric" value={it.quantity} onChange={(e) => item(i, { quantity: e.target.value })} />
              <Input aria-label={`قیمت واحد ${i + 1} به تومان`} inputMode="numeric" placeholder="قیمت (تومان)" value={it.unit_price} onChange={(e) => item(i, { unit_price: e.target.value })} required={i === 0} />
              <Button type="button" variant="ghost" aria-label={`حذف کالا ${i + 1}`} disabled={items.length === 1} onClick={() => setItems(items.filter((_, j) => j !== i))}><Trash2 size={16} /></Button>
            </div>
          ))}
          <Button type="button" variant="link" onClick={() => setItems([...items, empty])}>افزودن کالا</Button>
        </div>
        <div className="flex items-center justify-between rounded-xl bg-brand-soft p-3"><span className="text-sm">جمع سفارش</span><b>{money(total * 10, true)}</b></div>
        <div className="flex gap-2"><Button type="submit" loading={busy}>ثبت سفارش</Button><Button type="button" variant="ghost" onClick={onClose}>انصراف</Button></div>
      </form>
    </Modal>
  );
}

export default function Orders({ initialStage, ui }: { initialStage: string; ui: { hidden_order_actions: string[]; hidden_order_fields: string[] } }) {
  const can = (a: string) => !ui.hidden_order_actions.includes(a);
  const show = (f: string) => !ui.hidden_order_fields.includes(f);
  const toast = useToast();
  const qc = useQueryClient();
  const [text, setText] = useState("");
  const [f, setF] = useState({ q: "", source: "", stage: initialStage, status: "", days: "0" });
  const [page, setPage] = useState(1);
  const [picked, setPicked] = useState<Record<string, any>>({});
  const [sms, setSms] = useState(false);
  const [manual, setManual] = useState(false);
  const [busy, setBusy] = useState(false);
  useEffect(() => { const t = setTimeout(() => { setF((x) => (x.q === text ? x : { ...x, q: text })); }, 350); return () => clearTimeout(t); }, [text]);
  useEffect(() => { setPage(1); setPicked({}); }, [f]);
  const query = (extra: Record<string, string>) => new URLSearchParams(Object.entries({ ...f, ...extra }).filter(([, v]) => v !== "")).toString();
  const q = useQuery<any>({ queryKey: ["ordersync-orders", f, page], queryFn: () => api(`/ordersync/orders?${query({ page: String(page) })}`), placeholderData: (p: any) => p });
  const d = q.data;
  const reload = () => { qc.invalidateQueries({ queryKey: ["ordersync-orders"] }); qc.invalidateQueries({ queryKey: ["ordersync-dashboard"] }); };
  const chosen = Object.values(picked);
  const people = Array.from(new Map(chosen.filter((o) => o.person).map((o) => [o.person.id, { id: o.person.id, title: o.person.name }])).values());
  const stageName = (id: string) => d?.stages.find((s: any) => s.id === id)?.name ?? "";
  const pages = d ? Math.max(1, Math.ceil(d.total / d.size)) : 1;

  async function moveMany(list: any[], stage_id: string) {
    setBusy(true);
    let failed = 0;
    for (const o of list) {
      try { await api(`/items/${o.id}/move`, { method: "POST", json: { stage_id, version: o.version } }); } catch { failed++; }
    }
    setBusy(false); setPicked({}); reload();
    if (failed) toast.error(`${faDigits(failed)} سفارش جابه‌جا نشد`); else toast.success("مرحله عوض شد");
  }
  async function exportCsv() {
    try {
      const all = await api(`/ordersync/orders?${query({ size: "2000" })}`);
      const rows = [["شماره", "منبع", "شماره سفارش", "مشتری", "موبایل", "شهر", "کالاها", "مبلغ (ریال)", "مرحله", "وضعیت", "تاریخ"],
        ...all.items.map((o: any) => [o.number, o.source_label, o.order_id, o.person?.name, o.person?.phone, o.person?.city,
          o.lines.map((l: any) => `${l.title} × ${l.qty}`).join("، "), o.amount, stageName(o.stage_id), STATUS[o.status]?.[0], jDateTime(o.created_at)])];
      const url = URL.createObjectURL(new Blob(["\ufeff" + rows.map((r) => r.map(cell).join(",")).join("\r\n")], { type: "text/csv;charset=utf-8" }));
      const a = document.createElement("a"); a.href = url; a.download = "orders.csv"; a.click(); setTimeout(() => URL.revokeObjectURL(url), 1000);
      if (all.total > all.items.length) toast.error(`فقط ${faDigits(all.items.length)} سفارش تازه‌تر در فایل آمد`);
    } catch (e) { toast.error((e as Error).message); }
  }
  const select = (key: keyof typeof f, label: string, options: [string, string][]) => (
    <Select aria-label={label} value={f[key]} onChange={(e) => setF({ ...f, [key]: e.target.value })}>{options.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</Select>
  );

  return (
    <div className="space-y-3">
      <Card className="space-y-3">
        <div className="flex flex-wrap items-center gap-2">
          <SearchInput className="min-w-[14rem] flex-1" aria-label="جستجوی سفارش" placeholder="نام، موبایل یا شماره سفارش" value={text} onChange={(e) => setText(e.target.value)} onClear={() => setText("")} />
          {select("source", "منبع", [["", "همه‌ی منبع‌ها"], ...Object.keys(SOURCE_COLORS).map((k): [string, string] => [k, SOURCE_NAMES[k]])])}
          {select("stage", "مرحله", [["", "همه‌ی مرحله‌ها"], ...(d?.stages ?? []).map((s: any): [string, string] => [s.id, s.name])])}
          {select("status", "وضعیت", [["", "همه‌ی وضعیت‌ها"], ["open", "جاری"], ["won", "موفق"], ["lost", "ناموفق"]])}
          {select("days", "بازه", [["0", "همه‌ی زمان‌ها"], ["1", "امروز"], ["7", "۷ روز"], ["30", "۳۰ روز"], ["90", "۹۰ روز"]])}
        </div>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p className="text-sm text-hint">{d ? <><b className="text-text">{faDigits(d.total)}</b> سفارش، جمع <b className="text-text">{money(d.amount)}</b></> : "…"}</p>
          <div className="flex gap-2">{can("export") && <Button variant="outline" onClick={exportCsv}><Download size={16} aria-hidden /> خروجی اکسل</Button>}{can("manual") && <Button onClick={() => setManual(true)}><Plus size={16} aria-hidden /> سفارش دستی</Button>}</div>
        </div>
        {chosen.length > 0 && (
          <div className="flex flex-wrap items-center gap-2 rounded-xl bg-brand-soft p-2">
            <b className="px-2 text-sm">{faDigits(chosen.length)} انتخاب شده</b>
            {can("move") && <Select aria-label="انتقال انتخاب‌شده‌ها به مرحله" value="" disabled={busy} onChange={(e) => e.target.value && moveMany(chosen, e.target.value)}><option value="">انتقال به مرحله…</option>{d?.stages.map((s: any) => <option key={s.id} value={s.id}>{s.name}</option>)}</Select>}
            {can("sms") && <Button variant="outline" disabled={!people.length} onClick={() => setSms(true)}><MessageSquare size={16} aria-hidden /> پیامک به مشتریان</Button>}
            <Button variant="ghost" onClick={() => setPicked({})}>لغو انتخاب</Button>
          </div>
        )}
      </Card>

      {q.error ? <Empty title="سفارش‌ها بارگذاری نشد" hint={(q.error as Error).message} /> : !d ? <ListSkeleton rows={8} /> : d.items.length === 0 ? <Card><Empty title="سفارشی پیدا نشد" hint="فیلترها را تغییر دهید." /></Card> : (
        <>
          <label className="flex items-center gap-2 px-2 text-sm text-hint">
            <input type="checkbox" checked={d.items.every((o: any) => picked[o.id])} onChange={(e) => { const next = { ...picked }; d.items.forEach((o: any) => { if (e.target.checked) next[o.id] = o; else delete next[o.id]; }); setPicked(next); }} />
            انتخاب همه‌ی این صفحه
          </label>
          <ul className="space-y-2">{d.items.map((o: any) => (
            <li key={o.id} className="grid items-center gap-3 rounded-2xl border border-line bg-card p-3 shadow-sm transition hover:shadow-md lg:grid-cols-[auto_minmax(0,1.2fr)_minmax(0,1.4fr)_10rem_10rem]">
              <input type="checkbox" className="justify-self-start" aria-label={`انتخاب سفارش ${o.number}`} checked={!!picked[o.id]} onChange={(e) => { const next = { ...picked }; if (e.target.checked) next[o.id] = o; else delete next[o.id]; setPicked(next); }} />
              <div className="min-w-0">
                <Link href={`/deals/${o.id}`} className="block truncate font-bold hover:text-brand">{o.person?.name ?? o.title}</Link>
                <p className="flex flex-wrap items-center gap-x-2 text-xs text-hint">{show("phone") && o.person?.phone && <span dir="ltr">{o.person.phone}</span>}{show("city") && o.person?.city && <span>{o.person.city}</span>}</p>
              </div>
              <div className="min-w-0">
                <p className="flex items-center gap-2 text-xs"><SourceDot source={o.source} /><b>{o.source_label}</b>{show("order_id") && <span dir="ltr" className="truncate text-hint">{o.order_id}</span>}</p>
                {show("lines") && <p className="mt-1 truncate text-sm">{o.lines.map((l: any) => `${l.title} × ${faDigits(l.qty)}`).join("، ") || "—"}</p>}
                <p className="text-xs text-hint">{jDateTime(o.created_at)}</p>
              </div>
              <div>
                {show("amount") && <p className="font-black">{money(o.amount)}</p>}
                <div className="mt-1 flex flex-wrap gap-1"><Badge tone={STATUS[o.status]?.[1]}>{STATUS[o.status]?.[0]}</Badge>{show("pending") && o.pending > 0 && <Badge tone="warning">{faDigits(o.pending)} پیگیری</Badge>}</div>
              </div>
              <Select aria-label={`مرحله‌ی سفارش ${o.number}`} value={o.stage_id} disabled={busy || o.status !== "open" || !can("move")} onChange={(e) => moveMany([o], e.target.value)}>{d.stages.some((s: any) => s.id === o.stage_id) ? null : <option value={o.stage_id}>کاریز دیگر</option>}{d.stages.map((s: any) => <option key={s.id} value={s.id}>{s.name}</option>)}</Select>
            </li>
          ))}</ul>
          {pages > 1 && <div className="flex items-center justify-center gap-3"><Button variant="outline" disabled={page <= 1} onClick={() => setPage(page - 1)}>قبلی</Button><span className="text-sm text-hint">صفحه‌ی {faDigits(page)} از {faDigits(pages)}</span><Button variant="outline" disabled={page >= pages} onClick={() => setPage(page + 1)}>بعدی</Button></div>}
        </>
      )}
      {sms && <SendDialog open onClose={() => setSms(false)} initialPeople={people} />}
      <ManualOrder open={manual} onClose={() => setManual(false)} onDone={reload} />
    </div>
  );
}
