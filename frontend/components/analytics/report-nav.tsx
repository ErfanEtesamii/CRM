"use client";
// Didar-style report menu: grouped list with an icon per group; the open report is highlighted.
import Link from "next/link";
import { CalendarCheck, Filter, Hash, Sparkles, TrendingUp, type LucideIcon } from "lucide-react";
import { cn } from "@/components/ui";

const ICON: Record<string, LucideIcon> = { "تحلیل معاملات": Filter, "تحلیل فروش": TrendingUp, "تحلیل فعالیت‌ها": CalendarCheck, "گزارشات کارت‌ها": Hash, "تحلیل‌های بیشتر": Sparkles };

export default function ReportNav({ groups, active, query }: { groups: { group: string; reports: { key: string; title: string }[] }[]; active: string; query: string }) {
  return (
    <nav aria-label="فهرست گزارش‌ها" className="space-y-4 rounded-2xl border border-line bg-card p-3 shadow-sm print:hidden">
      {groups.map((g) => {
        const Icon = ICON[g.group] ?? Sparkles;
        return (
          <div key={g.group}>
            <p className="mb-1 flex items-center gap-2 px-2 text-sm font-extrabold"><Icon size={18} aria-hidden className="text-hint" />{g.group}</p>
            <ul>
              {g.reports.map((r) => {
                const on = r.key === active;
                return (
                  <li key={r.key}>
                    <Link href={`/analytics/reports/${r.key}${query ? `?${query}` : ""}`} aria-current={on ? "page" : undefined}
                      className={cn("relative block rounded-md py-2 pe-2 ps-8 text-sm transition", on ? "bg-teal-soft font-bold text-teal" : "text-text hover:bg-ov")}>
                      {on && <span aria-hidden className="absolute inset-y-1.5 start-0 w-[3px] rounded-full bg-teal" />}
                      {r.title}
                    </Link>
                  </li>
                );
              })}
            </ul>
          </div>
        );
      })}
    </nav>
  );
}
