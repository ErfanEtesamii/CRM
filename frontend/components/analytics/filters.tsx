"use client";
// Shared report filter bar (Didar: بازه، گام زمانی، کاریز، تیم، کاربر، شیوه آشنایی، گروه، برچسب، تعداد/مبلغ).
// The state is a plain query-param record so it can be saved as a favourite. Case reports list case pipelines.
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { useState } from "react";
import { Button, JalaliDateInput } from "@/components/ui";

export type Params = Record<string, string>;
const PERIODS: [string, string][] = [["this_month", "این ماه"], ["last_month", "ماه گذشته"], ["this_season", "این فصل"], ["this_year", "امسال"], ["custom", "بازه‌ی دلخواه"]];
const GRAN: [string, string][] = [["day", "روزانه"], ["week", "هفتگی"], ["month", "ماهانه"], ["season", "فصلی"], ["year", "سالانه"]];

function L({ t, children }: { t: string; children: React.ReactNode }) {
  return <label className="flex min-w-0 flex-col gap-1"><span className="text-xs font-medium text-hint">{t}</span>{children}</label>;
}

export default function Filters({ value, onChange, extra, kind = "deal", show = {} }: {
  value: Params; onChange: (p: Params) => void; extra?: React.ReactNode; kind?: "deal" | "case";
  show?: { unit?: boolean; granularity?: boolean; deals?: boolean };
}) {
  const s = { unit: true, granularity: true, deals: kind === "deal", ...show };
  const pipes = useQuery<any[]>({ queryKey: ["pipelines-all", kind], queryFn: async () => (await api(`/pipelines?kind=${kind}`)).items });
  const users = useQuery<any>({ queryKey: ["users-all"], queryFn: () => api("/users") });
  const teams = useQuery<any[]>({ queryKey: ["teams-all"], queryFn: () => api("/teams") });
  const sources = useQuery<any[]>({ queryKey: ["lookup", "sources"], queryFn: () => api("/lookups/sources"), enabled: s.deals });
  const groups = useQuery<any[]>({ queryKey: ["contact-groups", "person"], queryFn: () => api("/contact-groups?entity=person"), enabled: s.deals });
  const tags = useQuery<any[]>({ queryKey: ["lookup", "tags"], queryFn: () => api("/lookups/tags") });
  const set = (k: string, v: string) => onChange({ ...value, [k]: v });
  const ulist: any[] = Array.isArray(users.data) ? users.data : users.data?.items ?? [];
  const [more, setMore] = useState(false);
  const open = more || ["team_ids", "source_ids", "person_group_ids", "tag_ids"].some((k) => !!value[k]);
  const box = "min-h-9 w-full rounded-md border border-transparent bg-field px-3 text-sm text-text focus:border-accent";
  const sel = (k: string, label: string, all: string, items: any[] | undefined, name = (x: any) => x.name) => (
    <L t={label}><select aria-label={label} className={box} value={value[k] ?? ""} onChange={(e) => set(k, e.target.value)}>
      <option value="">{all}</option>{(items ?? []).map((x: any) => <option key={x.id} value={x.id}>{name(x)}</option>)}</select></L>
  );
  return (
    <div className="grid grid-cols-2 sm:grid-cols-[repeat(auto-fit,minmax(min(100%,12.5rem),1fr))] items-end gap-3 print:hidden">
      <L t="بازه"><select aria-label="بازه" className={box} value={value.period ?? "this_month"} onChange={(e) => set("period", e.target.value)}>{PERIODS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></L>
      {value.period === "custom" && <>
        <L t="از"><JalaliDateInput ariaLabel="از تاریخ" className="w-40" value={value.start ?? ""} onChange={(v) => set("start", v)} /></L>
        <L t="تا"><JalaliDateInput ariaLabel="تا تاریخ" className="w-40" value={value.end ?? ""} onChange={(v) => set("end", v)} /></L></>}
      {sel("pipeline_ids", "کاریز", "همه‌ی کاریزها", (pipes.data ?? []).filter((p: any) => !p.kind || p.kind === kind))}
      {sel("user_ids", "کاربر", "همه‌ی کاربران", ulist, (u) => u.deleted_at ? `${u.full_name} (حذف‌شده)` : u.full_name)}
      {open && <>
        {s.granularity && <L t="گام"><select aria-label="گام زمانی" className={box} value={value.granularity ?? "month"} onChange={(e) => set("granularity", e.target.value)}>{GRAN.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></L>}
        {sel("team_ids", "تیم", "همه‌ی تیم‌ها", teams.data)}
        {s.deals && sel("source_ids", "شیوه آشنایی", "همه‌ی شیوه‌ها", sources.data)}
        {s.deals && sel("person_group_ids", "گروه", "همه‌ی گروه‌ها", groups.data)}
        {sel("tag_ids", "برچسب", "همه‌ی برچسب‌ها", tags.data)}
        {s.unit && <L t="بر اساس"><select aria-label="واحد" className={box} value={value.unit ?? "count"} onChange={(e) => set("unit", e.target.value)}><option value="count">تعداد</option><option value="amount">مبلغ</option></select></L>}
      </>}
      {!open && <Button variant="ghost" className="justify-self-start" onClick={() => setMore(true)}>فیلتر بیشتر</Button>}
      {extra}
    </div>
  );
}
export const qs = (p: Params, extra: Params = {}) => new URLSearchParams(Object.entries({ ...p, ...extra }).filter(([, v]) => v)).toString();
