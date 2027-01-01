"use client";
// Jalali (Shamsi) date picker: a text field showing «۱۴۰۵/۰۹/۲۲» plus a month grid popover (Saturday first).
// Value in and out is an ISO date "YYYY-MM-DD" (what the API expects); typing «1405/9/22» also works.
import { useEffect, useMemo, useRef, useState } from "react";
import dayjs from "dayjs";
import jalaliday from "jalaliday";
import { CalendarDays, ChevronLeft, ChevronRight, X } from "lucide-react";
import { faDigits, toAsciiDigits } from "@/lib/fa";
import { holidayName } from "@/lib/holidays";
import { MONTHS } from "@/lib/jalali";
import { cn } from "./cn";

dayjs.extend(jalaliday);
const J = (iso?: string) => (iso ? dayjs(iso).calendar("jalali") : null);
const toIso = (y: number, m: number, d: number) => dayjs(`${y}-${m}-${d}`, { jalali: true } as never).calendar("gregory").format("YYYY-MM-DD");
const WD = ["ش", "ی", "د", "س", "چ", "پ", "ج"];

export function JalaliDateInput({ value, onChange, placeholder = "۱۴۰۵/۰۱/۰۱", className, ariaLabel, clearable }: {
  value?: string; onChange: (iso: string) => void; placeholder?: string; className?: string; ariaLabel?: string; clearable?: boolean;
}) {
  const [open, setOpen] = useState(false);
  const [txt, setTxt] = useState("");
  const j = J(value);
  const [view, setView] = useState<{ y: number; m: number }>(() => { const t = j ?? dayjs().calendar("jalali"); return { y: t.year(), m: t.month() + 1 }; });
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => { setTxt(j ? faDigits(j.format("YYYY/MM/DD")) : ""); if (j) setView({ y: j.year(), m: j.month() + 1 }); }, [value]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent) => { if (box.current && !box.current.contains(e.target as Node)) setOpen(false); };
    const esc = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", close); document.addEventListener("keydown", esc);
    return () => { document.removeEventListener("mousedown", close); document.removeEventListener("keydown", esc); };
  }, [open]);

  function commit(v: string) {
    const a = toAsciiDigits(v).trim();
    const m = a.match(/^(1[34]\d\d)[/-](\d{1,2})[/-](\d{1,2})$/);
    if (m) onChange(toIso(+m[1], +m[2], +m[3]));
    else if (!a && clearable) onChange("");
    else setTxt(j ? faDigits(j.format("YYYY/MM/DD")) : "");
  }

  const cells = useMemo(() => {
    const first = dayjs(`${view.y}-${view.m}-1`, { jalali: true } as never);
    const lead = (first.day() + 1) % 7;                                       // Saturday = 0
    const len = first.calendar("jalali").daysInMonth();
    return [...Array(lead).fill(null), ...Array.from({ length: len }, (_, i) => i + 1)];
  }, [view]);
  const today = dayjs().calendar("jalali");
  const move = (d: number) => setView((v) => { let m = v.m + d, y = v.y; if (m < 1) { m = 12; y--; } if (m > 12) { m = 1; y++; } return { y, m }; });

  return (
    <div ref={box} className={cn("relative", className)}>
      <div className="flex items-center rounded-md border border-transparent bg-field focus-within:border-accent">
        <input value={txt} onChange={(e) => setTxt(e.target.value)} onBlur={(e) => commit(e.target.value)} onFocus={() => setOpen(true)}
          onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); commit((e.target as HTMLInputElement).value); setOpen(false); } }}
          placeholder={placeholder} aria-label={ariaLabel ?? "تاریخ"} dir="ltr"
          className="min-h-9 w-full min-w-0 bg-transparent px-3 text-center text-sm text-text outline-none placeholder:text-hint" />
        {clearable && value ? <button type="button" aria-label="پاک کردن تاریخ" className="px-2 text-hint hover:text-text" onClick={() => onChange("")}><X size={14} /></button>
          : <button type="button" aria-label="باز کردن تقویم" className="px-2 text-hint hover:text-text" onClick={() => setOpen((o) => !o)}><CalendarDays size={16} /></button>}
      </div>
      {open && (
        <div role="dialog" aria-label="تقویم" className="absolute z-50 mt-1 w-64 rounded-xl border border-line bg-card p-3 shadow-pop">
          <div className="mb-2 flex items-center justify-between">
            <button type="button" aria-label="ماه قبل" className="rounded-md p-1 hover:bg-ov" onClick={() => move(-1)}><ChevronRight size={16} /></button>
            <span className="text-sm font-bold">{MONTHS[view.m - 1]} {faDigits(view.y)}</span>
            <button type="button" aria-label="ماه بعد" className="rounded-md p-1 hover:bg-ov" onClick={() => move(1)}><ChevronLeft size={16} /></button>
          </div>
          <div className="grid grid-cols-7 gap-0.5 text-center text-xs">
            {WD.map((w) => <span key={w} className="py-1 text-hint">{w}</span>)}
            {cells.map((d, i) => {
              if (d === null) return <span key={`e${i}`} />;
              const sel = j && j.year() === view.y && j.month() + 1 === view.m && j.date() === d;
              const isToday = today.year() === view.y && today.month() + 1 === view.m && today.date() === d;
              return (
                <button key={d} type="button" title={holidayName(view.y, view.m, d)} onClick={() => { onChange(toIso(view.y, view.m, d)); setOpen(false); }}
                  className={cn("h-8 rounded-md transition", sel ? "bg-accent font-bold text-on-accent" : isToday ? "ring-1 ring-accent" : "hover:bg-ov", (i % 7 === 6 || !!holidayName(view.y, view.m, d)) && !sel && "text-danger")}>
                  {faDigits(d)}
                </button>
              );
            })}
          </div>
          <div className="mt-2 flex justify-between text-xs">
            <button type="button" className="text-brand hover:underline" onClick={() => { onChange(dayjs().format("YYYY-MM-DD")); setOpen(false); }}>امروز</button>
            <button type="button" className="text-hint hover:underline" onClick={() => setOpen(false)}>بستن</button>
          </div>
        </div>
      )}
    </div>
  );
}
