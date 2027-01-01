"use client";
// The month beside the schedule fields: Saturday first, Fridays and official holidays in red.
import { useEffect, useState } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { faDigits } from "@/lib/fa";
import { holidayName } from "@/lib/holidays";
import { MONTHS, WEEKDAYS } from "@/lib/jalali";
import { addDays, addJMonths, jParts, monthGrid, monthStart, todayIso } from "@/lib/activities";
import { cn } from "@/components/ui";

const SHORT = ["ش", "ی", "د", "س", "چ", "پ", "ج"];

export default function ScheduleCalendar({ value, onChange }: { value: string; onChange: (iso: string) => void }) {
  const [view, setView] = useState(() => monthStart(value));
  useEffect(() => setView(monthStart(value)), [value]);
  const { y, m } = jParts(view);
  const days = monthGrid(view);
  const today = todayIso();
  const holidays = days.map(jParts).filter((p) => p.m === m && holidayName(p.y, p.m, p.d));
  const picked = jParts(value);
  const pickedName = holidayName(picked.y, picked.m, picked.d);

  return (
    <div className="rounded-xl border border-line bg-card2 p-2" role="group" aria-label="تقویم ماه">
      <div className="mb-1 flex items-center justify-between">
        <button type="button" aria-label="ماه قبل" className="rounded-md p-1.5 hover:bg-ov" onClick={() => setView(addJMonths(view, -1))}><ChevronRight size={16} /></button>
        <span className="text-sm font-bold">{MONTHS[m - 1]} {faDigits(y)}</span>
        <button type="button" aria-label="ماه بعد" className="rounded-md p-1.5 hover:bg-ov" onClick={() => setView(addJMonths(view, 1))}><ChevronLeft size={16} /></button>
      </div>
      <div className="grid grid-cols-7 gap-0.5 text-center text-xs">
        {SHORT.map((w, i) => <abbr key={w} title={WEEKDAYS[i]} className={cn("py-1 no-underline", i === 6 ? "text-danger" : "text-hint")}>{w}</abbr>)}
        {days.map((iso, i) => {
          const p = jParts(iso);
          const name = holidayName(p.y, p.m, p.d);
          const on = iso === value;
          const off = i % 7 === 6 || !!name;
          return (
            <button key={iso} type="button" title={name} aria-pressed={on} aria-label={`${faDigits(p.d)} ${MONTHS[p.m - 1]}${name ? `، تعطیل: ${name}` : ""}`}
              onClick={() => onChange(iso)}
              className={cn("h-8 rounded-md transition", on ? "bg-accent font-bold text-on-accent" : off ? "text-danger hover:bg-danger-soft" : "hover:bg-ov",
                !on && name && "bg-danger-soft", !on && iso === today && "ring-1 ring-accent", p.m !== m && !on && "opacity-40")}>
              {faDigits(p.d)}
            </button>
          );
        })}
      </div>
      {holidays.length > 0 && (
        <ul className="mt-2 space-y-0.5 border-t border-line pt-2 text-xs text-hint">
          {holidays.map((p) => <li key={p.d}><b className="text-danger">{faDigits(p.d)}</b> {holidayName(p.y, p.m, p.d)}</li>)}
        </ul>
      )}
      {(pickedName || new Date(`${value}T12:00:00`).getDay() === 5) && (
        <p role="status" className="mt-2 rounded-md bg-danger-soft px-2 py-1 text-xs text-danger">روز انتخابی تعطیل است{pickedName ? `: ${pickedName}` : " (جمعه)"}</p>
      )}
      <button type="button" className="mt-2 text-xs text-brand hover:underline" onClick={() => { onChange(addDays(today, 0)); setView(monthStart(today)); }}>امروز</button>
    </div>
  );
}
