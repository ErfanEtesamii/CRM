"use client";
// At-a-glance strip above the board: open / weighted / won / lost this month and the health flags. Health tiles are
// filters: one tap shows only those deals (same quick filter as the side panel).
import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, CircleDollarSign, Clock3, Hourglass, Scale, ThumbsDown, Trophy, Wind, type LucideIcon } from "lucide-react";
import { api } from "@/lib/api";
import { displayToman, faDigits } from "@/lib/fa";
import type { Kind, Quick } from "@/lib/pipelines";
import { cn } from "@/components/ui";

/** «۱۵٫۲ میلیون تومان»: short amounts for tiles, in the app's display currency */
export function shortMoney(rials: number): string {
  const toman = displayToman();
  const t = toman ? Math.round((rials || 0) / 10) : rials || 0;
  return `${shortNum(t)} ${toman ? "تومان" : "ریال"}`;
}
function shortNum(t: number): string {
  const f = (v: number) => faDigits(v.toFixed(v >= 100 ? 0 : 1).replace(/\.0$/, ""));
  if (t >= 1e9) return `${f(t / 1e9)} میلیارد`;
  if (t >= 1e6) return `${f(t / 1e6)} میلیون`;
  if (t >= 1e3) return `${f(t / 1e3)} هزار`;
  return faDigits(t);
}

type T = { key: string; label: string; value: number; hint?: string; icon: LucideIcon; tone: string; on?: boolean; onClick?: () => void };

export default function BoardGlance({ kind, pipelineId, quick, setQuick, refreshKey }: {
  kind: Kind; pipelineId: string; quick: Quick; setQuick: (q: Quick) => void; refreshKey: number;
}) {
  const g = useQuery<any>({ queryKey: ["board-glance", pipelineId, refreshKey], queryFn: () => api(`/pipelines/${pipelineId}/glance`) });
  const d = g.data;
  if (!d) return <div className="h-[58px] rounded-2xl skeleton" aria-hidden />;
  const flip = (k: keyof Quick) => setQuick({ ...quick, [k]: !quick[k] });
  const deal = kind === "deal";
  const tiles: T[] = [
    { key: "open", label: "جاری", value: d.open, hint: deal ? shortMoney(d.open_sum) : undefined, icon: CircleDollarSign, tone: "text-brand" },
    ...(deal && d.use_probability ? [{ key: "w", label: "وزنی", value: -1, hint: shortMoney(d.weighted), icon: Scale, tone: "text-info" }] : []),
    deal ? { key: "won", label: "موفق ماه", value: d.won_month, hint: d.won_sum ? shortMoney(d.won_sum) : undefined, icon: Trophy, tone: "text-success" }
      : { key: "closed", label: "بسته ماه", value: d.closed_month, icon: Trophy, tone: "text-success" },
    ...(deal ? [{ key: "lost", label: "ناموفق ماه", value: d.lost_month, icon: ThumbsDown, tone: "text-danger" }] : []),
    { key: "nn", label: "بی‌قدم بعدی", value: d.no_next, icon: AlertTriangle, tone: "text-warning", on: !!quick.no_activity, onClick: () => flip("no_activity") },
    { key: "od", label: "عقب‌افتاده", value: d.overdue, icon: Clock3, tone: "text-danger" },
    { key: "st", label: "راکد", value: d.stagnant, icon: Hourglass, tone: "text-warning", on: !!quick.stagnant, onClick: () => flip("stagnant") },
    { key: "rt", label: "فاسد", value: d.rotten, icon: Wind, tone: "text-danger", on: !!quick.rotten, onClick: () => flip("rotten") },
  ];
  return (
    <div className="flex gap-2 overflow-x-auto pb-0.5" role="group" aria-label={`خلاصه ${d.month}`}>
      {tiles.map((t) => {
        const zero = t.value === 0;
        const body = (
          <>
            <span className={cn("flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-ov", zero ? "text-hint" : t.tone)} aria-hidden><t.icon size={16} /></span>
            <span className="min-w-0 leading-tight">
              <span className="block whitespace-nowrap text-[11px] font-bold text-hint">{t.label}</span>
              <span className={cn("num block whitespace-nowrap font-extrabold", t.value === -1 ? "text-sm" : "text-lg", zero ? "text-hint" : "text-text")}>{t.value === -1 ? t.hint : faDigits(t.value)}</span>
              {t.value !== -1 && t.hint && <span className="block whitespace-nowrap text-[10.5px] text-hint">{t.hint}</span>}
            </span>
          </>
        );
        const cls = cn("flex min-w-[118px] flex-[1_0_auto] items-center gap-2 rounded-2xl border bg-card px-2.5 py-1.5 text-start shadow-sm transition", t.on ? "border-accent ring-2 ring-accent" : "border-line");
        return t.onClick
          ? <button key={t.key} type="button" aria-pressed={t.on} onClick={t.onClick} title="نمایش فقط همین‌ها" className={cn(cls, "hover:-translate-y-0.5 hover:border-accent")}>{body}</button>
          : <div key={t.key} className={cls}>{body}</div>;
      })}
    </div>
  );
}
