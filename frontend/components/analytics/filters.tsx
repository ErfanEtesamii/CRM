"use client";
// Shared period / pipeline / user / unit filter bar. The state is a plain query-param record so it can be saved as a favourite.
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { Input } from "@/components/ui";

export type Params = Record<string, string>;
const PERIODS: [string, string][] = [["this_month", "این ماه"], ["last_month", "ماه گذشته"], ["this_season", "این فصل"], ["this_year", "امسال"], ["custom", "بازه‌ی دلخواه (میلادی)"]];
const GRAN: [string, string][] = [["day", "روز"], ["week", "هفته"], ["month", "ماه"], ["season", "فصل"], ["year", "سال"]];

export default function Filters({ value, onChange, extra }: { value: Params; onChange: (p: Params) => void; extra?: React.ReactNode }) {
  const pipes = useQuery<any[]>({ queryKey: ["pipelines-all"], queryFn: async () => (await api("/pipelines?kind=deal")).items });
  const users = useQuery<any>({ queryKey: ["users-all"], queryFn: () => api("/users") });
  const set = (k: string, v: string) => onChange({ ...value, [k]: v });
  const sel = "rounded border px-2 py-1 text-sm";
  const ulist: any[] = Array.isArray(users.data) ? users.data : users.data?.items ?? [];
  return (
    <div className="flex flex-wrap items-center gap-2 print:hidden">
      <select aria-label="بازه" className={sel} value={value.period ?? "this_month"} onChange={(e) => set("period", e.target.value)}>{PERIODS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select>
      {value.period === "custom" && <><Input type="date" dir="ltr" className="w-36" value={value.start ?? ""} onChange={(e) => set("start", e.target.value)} /><Input type="date" dir="ltr" className="w-36" value={value.end ?? ""} onChange={(e) => set("end", e.target.value)} /></>}
      <select aria-label="گام زمانی" className={sel} value={value.granularity ?? "month"} onChange={(e) => set("granularity", e.target.value)}>{GRAN.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select>
      <select aria-label="کاریز" className={sel} value={value.pipeline_ids ?? ""} onChange={(e) => set("pipeline_ids", e.target.value)}><option value="">همه‌ی کاریزها</option>{(pipes.data ?? []).filter((p: any) => p.kind === "deal").map((p: any) => <option key={p.id} value={p.id}>{p.name}</option>)}</select>
      <select aria-label="کاربر" className={sel} value={value.user_ids ?? ""} onChange={(e) => set("user_ids", e.target.value)}><option value="">همه‌ی کاربران</option>{ulist.map((u: any) => <option key={u.id} value={u.id}>{u.full_name}</option>)}</select>
      <select aria-label="واحد" className={sel} value={value.unit ?? "count"} onChange={(e) => set("unit", e.target.value)}><option value="count">تعداد</option><option value="amount">مبلغ (ریال)</option></select>
      {extra}
    </div>
  );
}
export const qs = (p: Params, extra: Params = {}) => new URLSearchParams(Object.entries({ ...p, ...extra }).filter(([, v]) => v)).toString();
