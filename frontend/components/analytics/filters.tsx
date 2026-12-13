"use client";
// Shared period / pipeline / user / unit filter bar. The state is a plain query-param record so it can be saved as a favourite.
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { Input } from "@/components/ui";

export type Params = Record<string, string>;
const PERIODS: [string, string][] = [["this_month", "این ماه"], ["last_month", "ماه گذشته"], ["this_season", "این فصل"], ["this_year", "امسال"], ["custom", "بازه‌ی دلخواه"]];
const GRAN: [string, string][] = [["day", "روز"], ["week", "هفته"], ["month", "ماه"], ["season", "فصل"], ["year", "سال"]];

function L({ t, children }: { t: string; children: React.ReactNode }) {
  return <label className="flex min-w-[9rem] flex-1 flex-col gap-1 sm:flex-none"><span className="text-xs font-medium text-hint">{t}</span>{children}</label>;
}

export default function Filters({ value, onChange, extra }: { value: Params; onChange: (p: Params) => void; extra?: React.ReactNode }) {
  const pipes = useQuery<any[]>({ queryKey: ["pipelines-all"], queryFn: async () => (await api("/pipelines?kind=deal")).items });
  const users = useQuery<any>({ queryKey: ["users-all"], queryFn: () => api("/users") });
  const set = (k: string, v: string) => onChange({ ...value, [k]: v });
  const ulist: any[] = Array.isArray(users.data) ? users.data : users.data?.items ?? [];
  const box = "min-h-9 w-full rounded-md border border-line bg-field px-3 text-sm text-text";
  return (
    <div className="flex flex-wrap items-end gap-3 rounded-xl border border-line bg-card p-3 shadow-sm print:hidden">
      <L t="بازه‌ی زمانی"><select aria-label="بازه" className={box} value={value.period ?? "this_month"} onChange={(e) => set("period", e.target.value)}>{PERIODS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></L>
      {value.period === "custom" && <>
        <L t="از تاریخ"><Input type="date" dir="ltr" className="w-40" value={value.start ?? ""} onChange={(e) => set("start", e.target.value)} /></L>
        <L t="تا تاریخ"><Input type="date" dir="ltr" className="w-40" value={value.end ?? ""} onChange={(e) => set("end", e.target.value)} /></L></>}
      <L t="دسته‌بندی زمانی"><select aria-label="گام زمانی" className={box} value={value.granularity ?? "month"} onChange={(e) => set("granularity", e.target.value)}>{GRAN.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></L>
      <L t="کاریز"><select aria-label="کاریز" className={box} value={value.pipeline_ids ?? ""} onChange={(e) => set("pipeline_ids", e.target.value)}><option value="">همه‌ی کاریزها</option>{(pipes.data ?? []).filter((p: any) => p.kind === "deal").map((p: any) => <option key={p.id} value={p.id}>{p.name}</option>)}</select></L>
      <L t="کاربر"><select aria-label="کاربر" className={box} value={value.user_ids ?? ""} onChange={(e) => set("user_ids", e.target.value)}><option value="">همه‌ی کاربران</option>{ulist.map((u: any) => <option key={u.id} value={u.id}>{u.full_name}</option>)}</select></L>
      <L t="نمایش بر اساس"><select aria-label="واحد" className={box} value={value.unit ?? "count"} onChange={(e) => set("unit", e.target.value)}><option value="count">تعداد</option><option value="amount">مبلغ</option></select></L>
      {extra}
    </div>
  );
}
export const qs = (p: Params, extra: Params = {}) => new URLSearchParams(Object.entries({ ...p, ...extra }).filter(([, v]) => v)).toString();
