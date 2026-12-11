"use client";
// Line-items editor (SPEC 6.2.2): product search by code / title / marketplace code, qty, unit price,
// discount, tax, live totals (lib/money.ts = the backend arithmetic) and a stock badge per line
// (green free, amber reserved by other deals, red short). Used on deals and in proformas / invoices.
import { useEffect, useRef, useState } from "react";
import { Plus, X } from "lucide-react";
import { api } from "@/lib/api";
import { faDigits, money, toAsciiDigits } from "@/lib/fa";
import { docTotals, lineAmounts } from "@/lib/money";
import { emptyLine, type Line } from "@/lib/billing";
import { Button, cn, Input, Select } from "@/components/ui";

export const num = (v: any) => Number(toAsciiDigits(String(v ?? "")).replace(/[^\d.]/g, "")) || 0;
const BADGE: Record<string, { cls: string; label: string }> = {
  green: { cls: "bg-green-100 text-green-700", label: "موجود" },
  amber: { cls: "bg-amber-100 text-amber-700", label: "رزرو شده" },
  red: { cls: "bg-red-100 text-red-700", label: "ناموجود" },
};

export function toPayload(rows: Line[]) {
  return rows.filter((r) => r.title.trim()).map((r) => ({
    product_id: r.product_id ?? null, title: r.title, code: r.code ?? null, unit: r.unit ?? null, qty: num(r.qty), unit_price: num(r.unit_price),
    discount_type: r.discount_type, discount_value: num(r.discount_value), tax_percent: num(r.tax_percent),
  }));
}

function ProductSearch({ onPick }: { onPick: (p: any) => void }) {
  const [q, setQ] = useState("");
  const [hits, setHits] = useState<any[]>([]);
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!q.trim()) { setHits([]); return; }
    const t = setTimeout(() => api(`/products?q=${encodeURIComponent(q)}&active=true&size=8`).then((r) => { setHits(r.items); setOpen(true); }).catch(() => setHits([])), 200);
    return () => clearTimeout(t);
  }, [q]);
  return (
    <div className="relative" ref={box}>
      <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="جستجوی محصول (کد، عنوان، کد بازار)…" aria-label="جستجوی محصول" className="py-1" />
      {open && hits.length > 0 && (
        <ul className="absolute z-20 mt-1 max-h-60 w-full min-w-[22rem] overflow-y-auto rounded-lg border bg-white text-sm shadow-lg dark:bg-stone-900">
          {hits.map((p) => {
            const st = Object.values(p.stock ?? {}).reduce((a: number, s: any) => a + s.on_hand, 0);
            return (
              <li key={p.id}>
                <button type="button" className="flex w-full items-center justify-between gap-2 px-3 py-2 text-right hover:bg-stone-100 dark:hover:bg-stone-800"
                  onClick={() => { onPick(p); setQ(""); setHits([]); setOpen(false); }}>
                  <span>{p.title} <span className="text-xs text-stone-400" dir="ltr">{p.code}</span></span>
                  <span className="text-xs text-stone-500">{money(p.price)} · موجودی {faDigits(st)}</span>
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}

export default function LineItems({ rows, onChange, itemId, shipping, docDiscount, onShipping, onDocDiscount, readOnly = false, defaultTax = 0 }: {
  rows: Line[]; onChange: (r: Line[]) => void; itemId?: string | null; shipping?: number; docDiscount?: number;
  onShipping?: (n: number) => void; onDocDiscount?: (n: number) => void; readOnly?: boolean; defaultTax?: number;
}) {
  const [avail, setAvail] = useState<Record<number, any>>({});
  const key = JSON.stringify(rows.map((r) => [r.product_id, r.qty]));
  useEffect(() => {
    const lines = rows.map((r) => ({ product_id: r.product_id, qty: num(r.qty) }));
    if (!lines.some((l) => l.product_id)) { setAvail({}); return; }
    const t = setTimeout(() => api("/products/availability", { method: "POST", json: { item_id: itemId ?? null, lines } })
      .then((r: any[]) => setAvail(Object.fromEntries(r.map((x, i) => [i, x])))).catch(() => {}), 250);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, itemId]);
  const set = (i: number, k: keyof Line, v: any) => onChange(rows.map((r, j) => (j === i ? { ...r, [k]: v } : r)));
  const asInput = (r: Line) => ({ qty: num(r.qty), unit_price: num(r.unit_price), discount_type: r.discount_type, discount_value: num(r.discount_value), tax_percent: num(r.tax_percent) });
  const t = docTotals(rows.filter((r) => r.title.trim()).map(asInput), shipping ?? 0, docDiscount ?? 0);
  const pickProduct = (p: any) => {
    const row: Line = { product_id: p.id, title: p.title, code: p.code, unit: p.unit, qty: 1, unit_price: p.price, discount_type: "amount", discount_value: 0, tax_percent: p.tax_percent };
    const empty = rows.findIndex((r) => !r.title.trim() && !r.product_id);
    onChange(empty >= 0 ? rows.map((r, j) => (j === empty ? row : r)) : [...rows, row]);
  };
  return (
    <div className="space-y-2 text-sm" data-testid="line-items">
      {!readOnly && <ProductSearch onPick={pickProduct} />}
      <div className="hidden grid-cols-12 gap-1 px-1 text-xs text-stone-500 md:grid">
        <span className="col-span-4">شرح کالا</span><span className="col-span-1">تعداد</span><span className="col-span-2">قیمت واحد (ریال)</span>
        <span className="col-span-2">تخفیف</span><span className="col-span-1">مالیات٪</span><span className="col-span-2">جمع ردیف</span>
      </div>
      {rows.map((r, i) => {
        const a = lineAmounts(asInput(r));
        const av = avail[i];
        return (
          <div key={i} className="grid grid-cols-12 items-center gap-1" data-testid="line-row">
            <div className="col-span-4">
              <Input className="py-1" placeholder="عنوان کالا" value={r.title} disabled={readOnly} onChange={(e) => set(i, "title", e.target.value)} aria-label="عنوان محصول" />
              {av?.badge && <span data-testid="stock-badge" data-badge={av.badge} className={cn("mt-0.5 inline-block rounded px-1.5 text-[11px]", BADGE[av.badge].cls)}>{BADGE[av.badge].label} · {faDigits(av.free)}</span>}
            </div>
            <Input className="col-span-1 py-1" value={r.qty} disabled={readOnly} onChange={(e) => set(i, "qty", e.target.value)} aria-label="تعداد" />
            <Input className="col-span-2 py-1" value={r.unit_price} disabled={readOnly} onChange={(e) => set(i, "unit_price", e.target.value)} aria-label="قیمت واحد" />
            <div className="col-span-2 flex gap-1">
              <Input className="w-full py-1" value={r.discount_value} disabled={readOnly} onChange={(e) => set(i, "discount_value", e.target.value)} aria-label="تخفیف" />
              <Select className="py-1 text-xs" value={r.discount_type} disabled={readOnly} onChange={(e) => set(i, "discount_type", e.target.value)} aria-label="نوع تخفیف"><option value="amount">ریال</option><option value="percent">٪</option></Select>
            </div>
            <Input className="col-span-1 py-1" value={r.tax_percent} disabled={readOnly} onChange={(e) => set(i, "tax_percent", e.target.value)} aria-label="مالیات ٪" />
            <span className="col-span-1 text-xs" data-testid="line-total">{faDigits(a.total.toLocaleString("en-US"))}</span>
            {!readOnly && <button className="col-span-1" aria-label="حذف ردیف" onClick={() => onChange(rows.filter((_, j) => j !== i))}><X size={14} /></button>}
          </div>
        );
      })}
      {!readOnly && <Button type="button" variant="ghost" onClick={() => onChange([...rows, emptyLine(defaultTax)])}><Plus size={14} /> ردیف خالی</Button>}
      <div className="mr-auto w-full max-w-xs space-y-1 rounded-lg bg-stone-50 p-3 dark:bg-stone-800" data-testid="totals">
        <Row k="جمع اقلام" v={t.subtotal} />
        {onDocDiscount && (
          <div className="flex items-center justify-between gap-2">تخفیف کل فاکتور
            <Input className="w-32 py-1" value={docDiscount ?? 0} disabled={readOnly} onChange={(e) => onDocDiscount(num(e.target.value))} aria-label="تخفیف کل" /></div>
        )}
        <Row k="مالیات" v={t.tax_total} />
        {onShipping && (
          <div className="flex items-center justify-between gap-2">هزینه ارسال
            <Input className="w-32 py-1" value={shipping ?? 0} disabled={readOnly} onChange={(e) => onShipping(num(e.target.value))} aria-label="هزینه ارسال" /></div>
        )}
        <div className="flex justify-between border-t pt-1 font-bold"><span>مبلغ قابل پرداخت</span><span data-testid="grand-total">{money(t.total)}</span></div>
      </div>
    </div>
  );
}

function Row({ k, v }: { k: string; v: number }) {
  return <div className="flex justify-between"><span>{k}</span><span>{money(v)}</span></div>;
}
