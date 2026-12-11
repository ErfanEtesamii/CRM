"use client";
// Calendar (SPEC 5.2.2): day / week / month, Saturday first, drag an activity to another day or hour to
// reschedule, drag its bottom edge to change the duration.
import { useMemo, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { api } from "@/lib/api";
import { faDigits } from "@/lib/fa";
import { WEEKDAYS } from "@/lib/jalali";
import { addDays, addJMonths, dayLabel, jParts, monthGrid, monthStart, monthTitle, todayIso, weekStart, type Activity } from "@/lib/activities";
import { Button, cn, Select } from "@/components/ui";
import type { ActivityUI } from "./activity-ui";
import TypeIcon from "./type-icon";

const HOUR_PX = 44;
const FIRST_HOUR = 7;
const HOURS = Array.from({ length: 16 }, (_, i) => i + FIRST_HOUR);

export default function CalendarView({ ui, scope, ownerId, typeIds }: { ui: ActivityUI; scope: string; ownerId?: string; typeIds: string[] }) {
  const [mode, setMode] = useState<"day" | "week" | "month">("week");
  const [cursor, setCursor] = useState(todayIso());
  const range = useMemo(() => {
    if (mode === "day") return [cursor, cursor];
    if (mode === "week") { const s = weekStart(cursor); return [s, addDays(s, 6)]; }
    const g = monthGrid(cursor);
    return [g[0], g[41]];
  }, [mode, cursor]);
  const q = useQuery<{ rows: Activity[] }>({
    queryKey: ["act-cal", "view", scope, ownerId, range[0], range[1]],
    queryFn: () => api(`/activities-calendar?start=${range[0]}&end=${range[1]}&scope=${scope}${ownerId ? `&owner_id=${ownerId}` : ""}`),
  });
  const rows = (q.data?.rows ?? []).filter((a) => !typeIds.length || (a.type && typeIds.includes(a.type.id)));
  const byDay = useMemo(() => {
    const m: Record<string, Activity[]> = {};
    for (const a of rows) (m[a.due_date] ??= []).push(a);
    return m;
  }, [rows]);

  async function move(id: string, date: string, time?: string | null) {
    await ui.act(`/activities/${id}/reschedule`, time === undefined ? { due_date: date, keep_time: true } : { due_date: date, due_time: time });
  }
  function shift(n: number) {
    setCursor(mode === "day" ? addDays(cursor, n) : mode === "week" ? addDays(cursor, 7 * n) : addJMonths(cursor, n));
  }
  const title = mode === "day" ? dayLabel(cursor) : mode === "week" ? `${dayLabel(range[0])} تا ${dayLabel(range[1])}` : monthTitle(cursor);

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <Button variant="ghost" aria-label="قبلی" onClick={() => shift(-1)}><ChevronRight size={16} /></Button>
        <Button variant="outline" onClick={() => setCursor(todayIso())}>امروز</Button>
        <Button variant="ghost" aria-label="بعدی" onClick={() => shift(1)}><ChevronLeft size={16} /></Button>
        <span className="font-medium" data-testid="calendar-title">{title}</span>
        <Select className="mr-auto" value={mode} onChange={(e) => setMode(e.target.value as any)} aria-label="نمای تقویم">
          <option value="day">روز</option><option value="week">هفته</option><option value="month">ماه</option>
        </Select>
      </div>
      {mode === "month" ? <Month cursor={cursor} byDay={byDay} ui={ui} onDrop={move} />
        : <TimeGrid days={mode === "day" ? [cursor] : Array.from({ length: 7 }, (_, i) => addDays(range[0], i))} byDay={byDay} ui={ui} onDrop={move} />}
    </div>
  );
}

function Month({ cursor, byDay, ui, onDrop }: { cursor: string; byDay: Record<string, Activity[]>; ui: ActivityUI; onDrop: (id: string, d: string) => void }) {
  const grid = monthGrid(cursor);
  const month = jParts(monthStart(cursor)).m;
  const today = todayIso();
  return (
    <div className="grid grid-cols-7 overflow-hidden rounded-lg border border-stone-200 text-xs">
      {WEEKDAYS.map((w) => <div key={w} className="border-b bg-stone-50 p-1 text-center font-medium">{w}</div>)}
      {grid.map((d) => (
        <div key={d} data-testid="cal-day" data-date={d} onDragOver={(e) => e.preventDefault()}
          onDrop={(e) => { e.preventDefault(); const id = e.dataTransfer.getData("text/activity"); if (id) onDrop(id, d); }}
          className={cn("min-h-24 border-b border-l p-1", jParts(d).m !== month && "bg-stone-50 text-stone-400", d === today && "bg-brand-soft/40")}>
          <p className="mb-1 font-medium">{faDigits(jParts(d).d)}</p>
          {(byDay[d] ?? []).slice(0, 4).map((a) => <Chip key={a.id} a={a} ui={ui} />)}
          {(byDay[d]?.length ?? 0) > 4 && <p className="text-stone-400">+{faDigits(byDay[d].length - 4)}</p>}
        </div>
      ))}
    </div>
  );
}

function Chip({ a, ui }: { a: Activity; ui: ActivityUI }) {
  return (
    <button draggable={a.can_edit && !a.done} onDragStart={(e) => e.dataTransfer.setData("text/activity", a.id)} onClick={() => ui.openDetail(a.id)}
      data-testid="cal-item" data-id={a.id}
      className={cn("mb-0.5 flex w-full items-center gap-1 truncate rounded px-1 py-0.5 text-right", a.done ? "bg-stone-100 text-stone-400 line-through" : a.overdue ? "bg-red-100 text-red-800" : "bg-sky-100 text-sky-900")}>
      <TypeIcon icon={a.type?.icon} color={a.type?.color} size={11} />
      <span className="truncate">{a.due_time ? faDigits(a.due_time) + " " : ""}{a.title}</span>
    </button>
  );
}

function TimeGrid({ days, byDay, ui, onDrop }: { days: string[]; byDay: Record<string, Activity[]>; ui: ActivityUI; onDrop: (id: string, d: string, t?: string | null) => void }) {
  const today = todayIso();
  const [resize, setResize] = useState<{ id: string; start: number; base: number; cur: number } | null>(null);
  const resizeRef = useRef(resize);
  resizeRef.current = resize;
  const mins = (s: string) => Number(s.slice(0, 2)) * 60 + Number(s.slice(3, 5));
  function startResize(e: React.PointerEvent, a: Activity) {
    e.stopPropagation();
    e.preventDefault();
    const r = { id: a.id, start: e.clientY, base: a.duration_min || 30, cur: a.duration_min || 30 };
    setResize(r);
    const onMove = (ev: PointerEvent) => {
      const cur = Math.max(15, Math.round((r.base + ((ev.clientY - r.start) / HOUR_PX) * 60) / 15) * 15);
      setResize({ ...r, cur });
    };
    const onUp = async () => {
      window.removeEventListener("pointermove", onMove);
      window.removeEventListener("pointerup", onUp);
      const last = resizeRef.current;
      setResize(null);
      if (last && last.cur !== last.base) {
        await ui.act(`/activities/${a.id}/reschedule`, { due_date: a.due_date, keep_time: true, duration_min: last.cur });
      }
    };
    window.addEventListener("pointermove", onMove);
    window.addEventListener("pointerup", onUp);
  }
  return (
    <div className="overflow-x-auto rounded-lg border border-stone-200">
      <div className="grid min-w-[44rem]" style={{ gridTemplateColumns: `3rem repeat(${days.length}, 1fr)` }}>
        <div className="border-b bg-stone-50" />
        {days.map((d) => (
          <div key={d} className={cn("border-b border-r bg-stone-50 p-1 text-center text-xs font-medium", d === today && "text-brand")}>
            {dayLabel(d)}
            <div data-testid="cal-day" data-date={d} className="mt-1 min-h-6 space-y-0.5 text-right font-normal" onDragOver={(e) => e.preventDefault()}
              onDrop={(e) => { e.preventDefault(); const id = e.dataTransfer.getData("text/activity"); if (id) onDrop(id, d, null); }}>
              {(byDay[d] ?? []).filter((a) => !a.due_time).map((a) => <Chip key={a.id} a={a} ui={ui} />)}
            </div>
          </div>
        ))}
        <div className="relative" style={{ height: HOURS.length * HOUR_PX }}>
          {HOURS.map((h, i) => <div key={h} className="absolute w-full pr-1 text-[10px] text-stone-400" style={{ top: i * HOUR_PX }}>{faDigits(h)}:۰۰</div>)}
        </div>
        {days.map((d) => (
          <div key={d} className="relative border-r" style={{ height: HOURS.length * HOUR_PX }}>
            {HOURS.map((h, i) => (
              <div key={h} data-testid="cal-slot" data-date={d} data-hour={h} className="absolute w-full border-t border-stone-100" style={{ top: i * HOUR_PX, height: HOUR_PX }}
                onDragOver={(e) => e.preventDefault()}
                onDrop={(e) => { e.preventDefault(); const id = e.dataTransfer.getData("text/activity"); if (id) onDrop(id, d, `${String(h).padStart(2, "0")}:00`); }} />
            ))}
            {(byDay[d] ?? []).filter((a) => a.due_time).map((a) => {
              const top = ((mins(a.due_time!) - FIRST_HOUR * 60) / 60) * HOUR_PX;
              const dur = resize?.id === a.id ? resize.cur : a.duration_min || 30;
              if (top < 0) return null;
              return (
                <div key={a.id} draggable={a.can_edit && !a.done} onDragStart={(e) => e.dataTransfer.setData("text/activity", a.id)}
                  data-testid="cal-item" data-id={a.id}
                  className={cn("absolute right-0.5 left-0.5 overflow-hidden rounded px-1 text-[11px]", a.done ? "bg-stone-100 text-stone-400 line-through" : a.overdue ? "bg-red-100 text-red-800" : "bg-sky-100 text-sky-900")}
                  style={{ top, height: Math.max((dur / 60) * HOUR_PX, 18) }}>
                  <button className="w-full truncate text-right" onClick={() => ui.openDetail(a.id)}>{faDigits(a.due_time!)} {a.title}</button>
                  {a.can_edit && !a.done && <span role="separator" aria-label="تغییر مدت" onPointerDown={(e) => startResize(e, a)} className="absolute inset-x-0 bottom-0 h-1.5 cursor-ns-resize bg-sky-300/60" />}
                </div>
              );
            })}
          </div>
        ))}
      </div>
    </div>
  );
}
