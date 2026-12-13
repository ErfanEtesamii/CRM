"use client";
// Forecast view (SPEC 4.2.5 / 4.6): one column per Jalali month with count, raw and weighted sums;
// drawer of open deals without an expected close date; drop a card on a month = last day of that month.
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ChevronLeft, ChevronRight, ChevronsLeft, ChevronsRight, HelpCircle, Scale } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import { faDigits, money } from "@/lib/fa";
import { jalaliToIso } from "@/lib/jalali";
import { toAsciiDigits } from "@/lib/fa";
import { Button, cn, Input, Modal, Num, ListSkeleton } from "@/components/ui";
import ItemCard from "@/components/pipelines/item-card";
import { cleanQuick, type Card, type Quick } from "@/lib/pipelines";

function shift(iso: string, months: number) {
  const d = new Date(iso + "T12:00:00Z");
  d.setUTCDate(d.getUTCDate() + Math.round(months * 30.5));
  return d.toISOString().slice(0, 10);
}

export default function ForecastView({ pipelineId, quick, filter, refreshKey, onToast }: {
  pipelineId: string; quick: Quick; filter: any; refreshKey: number; onToast: (m: string) => void;
}) {
  const [start, setStart] = useState<string | null>(null);
  const [guide, setGuide] = useState(false);
  const [bulkDate, setBulkDate] = useState("");
  const [bulkOpen, setBulkOpen] = useState(false);
  const [overMonth, setOverMonth] = useState<string | null>(null);
  const body = { pipeline_id: pipelineId, start, months: 6, quick: cleanQuick(quick), filter };
  const f = useQuery({ queryKey: ["forecast", body, refreshKey], queryFn: () => api("/items/forecast", { method: "POST", json: body }) });
  const first = f.data?.columns?.[0]?.start;
  const go = (m: number) => setStart(shift(first ?? new Date().toISOString().slice(0, 10), m));

  async function dropOn(month: any, e: React.DragEvent) {
    setOverMonth(null);
    const raw = e.dataTransfer.getData("application/json");
    if (!raw) return;
    const c: Card = JSON.parse(raw);
    try {
      await api(`/items/${c.id}`, { method: "PATCH", json: { version: c.version, data: { expected_close_date: month.end } } });
      f.refetch();
    } catch (err) { onToast((err as ApiError).message); }
  }
  async function setAll() {
    try {
      const r = await api("/items/forecast/set-dates", { method: "POST", json: { pipeline_id: pipelineId, date: jalaliToIso(toAsciiDigits(bulkDate)) } });
      onToast(`تاریخ ${faDigits(r.updated)} معامله تعیین شد`);
      setBulkOpen(false);
      f.refetch();
    } catch (err) { onToast((err as ApiError).message); }
  }
  const drag = (c: Card) => (e: React.DragEvent) => e.dataTransfer.setData("application/json", JSON.stringify(c));
  if (!f.data) return <ListSkeleton rows={6} />;
  return (
    <div className="flex gap-3">
      <div className="min-w-0 flex-1 space-y-2">
        <div className="flex items-center gap-1">
          <Button variant="ghost" aria-label="شش ماه قبل" onClick={() => go(-6)}><ChevronsRight size={16} /></Button>
          <Button variant="ghost" aria-label="ماه قبل" onClick={() => go(-1)}><ChevronRight size={16} /></Button>
          <Button variant="outline" onClick={() => setStart(null)}>امروز</Button>
          <Button variant="ghost" aria-label="ماه بعد" onClick={() => go(1)}><ChevronLeft size={16} /></Button>
          <Button variant="ghost" aria-label="شش ماه بعد" onClick={() => go(6)}><ChevronsLeft size={16} /></Button>
          <Button variant="ghost" className="mr-auto" onClick={() => setGuide(true)}><HelpCircle size={16} /> راهنما</Button>
        </div>
        <div className="flex h-[calc(100vh-15rem)] gap-3 overflow-x-auto pb-2">
          {f.data.columns.map((m: any) => (
            <section key={m.start} className={cn("flex h-full w-60 shrink-0 flex-col overflow-hidden rounded-xl border bg-ov transition-colors", overMonth === m.start ? "border-accent border-dashed bg-brand-soft" : "border-transparent")} aria-label={m.label} data-testid="forecast-month"
              onDragOver={(e) => { e.preventDefault(); setOverMonth(m.start); }} onDragLeave={() => setOverMonth((v) => (v === m.start ? null : v))} onDrop={(e) => dropOn(m, e)}>
              <header className="shrink-0 rounded-t-xl bg-card p-2 text-sm ">
                <p className="font-medium">{m.label}</p>
                <p className="text-xs text-hint"><Num>{faDigits(m.count)}</Num> معامله<span className="mx-1">|</span><Num>{money(m.raw)}</Num></p>
                {f.data.use_probability && <p className="flex items-center gap-1 text-xs text-brand" title="جمع وزنی: مبلغ × احتمال موفقیت"><Scale size={12} aria-hidden /> {money(m.weighted)}</p>}
              </header>
              <div className="flex flex-1 flex-col gap-2 overflow-y-auto p-2">
                {m.items.map((c: Card) => <ItemCard key={c.id} c={c} draggable onDragStart={drag(c)} progress />)}
              </div>
            </section>
          ))}
        </div>
      </div>
      <aside className="w-64 shrink-0 space-y-2 rounded-xl border bg-card p-2 " aria-label="بدون تاریخ احتمالی بستن">
        <p className="text-sm font-medium">معاملات باز بدون تاریخ احتمالی بستن</p>
        <p className="text-xs text-hint"><Num>{faDigits(f.data.no_date.count)}</Num> معامله<span className="mx-1">|</span><Num>{money(f.data.no_date.raw)}</Num></p>
        {f.data.no_date.count > 0 && <Button variant="outline" className="w-full" onClick={() => setBulkOpen(true)}>تعیین تاریخ برای تمام معاملات باز</Button>}
        <div className="flex max-h-[60vh] flex-col gap-2 overflow-y-auto">
          {f.data.no_date.items.map((c: Card) => <ItemCard key={c.id} c={c} draggable onDragStart={drag(c)} progress />)}
        </div>
      </aside>
      <Modal open={guide} onClose={() => setGuide(false)} title="راهنمای پیش‌بینی">
        <ul className="list-disc space-y-1 pr-5 text-sm">
          <li>هر ستون یک ماه شمسی است و معاملات باز با «تاریخ احتمالی بستن» در آن ماه را نشان می‌دهد.</li>
          <li>جمع اول، جمع مبلغ معاملات است. جمع کنار نماد ترازو، جمع وزنی است: مبلغ هر معامله × احتمال موفقیت آن.</li>
          <li>با کشیدن کارت روی یک ماه، تاریخ احتمالی بستن روی آخرین روز همان ماه تنظیم می‌شود؛ بعداً در صفحه معامله قابل ویرایش است.</li>
          <li>ستون کناری معاملات بدون تاریخ را نشان می‌دهد.</li>
        </ul>
        <div className="mt-4 flex justify-end"><Button onClick={() => setGuide(false)}>متوجه شدم</Button></div>
      </Modal>
      <Modal open={bulkOpen} onClose={() => setBulkOpen(false)} title="تعیین تاریخ برای تمام معاملات باز">
        <p className="mb-2 text-sm text-hint">تاریخ احتمالی بستن همه معاملات باز بدون تاریخ (که شما می‌بینید) روی این تاریخ تنظیم می‌شود.</p>
        <Input placeholder="۱۴۰۵/۱۰/۳۰" value={bulkDate} onChange={(e) => setBulkDate(e.target.value)} aria-label="تاریخ شمسی" dir="ltr" />
        <div className="mt-4 flex justify-end gap-2"><Button variant="ghost" onClick={() => setBulkOpen(false)}>انصراف</Button><Button onClick={setAll} disabled={!bulkDate}>ثبت</Button></div>
      </Modal>
    </div>
  );
}
