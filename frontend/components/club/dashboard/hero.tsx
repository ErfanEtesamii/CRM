import Link from "next/link";
import { Download, Gift, Store, Users } from "lucide-react";
import { download } from "@/lib/api";
import { faDigits, money } from "@/lib/fa";
import { Tip, cn } from "@/components/ui";
import { count, pct } from "./shared";

const RANGES = [{ days: 7, label: "۷ روز" }, { days: 30, label: "۳۰ روز" }, { days: 90, label: "۹۰ روز" }, { days: 365, label: "یک سال" }];
const action = "inline-flex min-h-10 items-center gap-2 rounded-md px-4 text-sm font-bold transition duration-150 active:scale-[.98]";

const glass = "rounded-xl border border-rail-on bg-rail-hover px-4 py-3";

/** Banner in the brand gradient: title and actions on one line, then the figures of the range side by side. */
export function Hero({ days, onDays, data }: { days: number; onDays: (d: number) => void; data?: any }) {
  const has = data && data.active_members > 0;
  const share = Math.min(100, Math.max(0, Math.round((data?.member_revenue_share ?? 0) * 100)));
  return (
    <header className="relative overflow-hidden rounded-2xl p-4 text-rail-fg md:p-6" style={{ background: "radial-gradient(120% 160% at 0% 0%, color-mix(in srgb, var(--hero-alert) 16%, transparent), transparent 45%), linear-gradient(120deg, var(--hero-a), var(--hero-b) 55%, var(--hero-c))", boxShadow: "var(--ds-elev-2)" }}>
      <Gift aria-hidden size={220} strokeWidth={1} className="pointer-events-none absolute -bottom-16 end-6 -rotate-12 opacity-[.06]" />

      <div className="relative flex flex-wrap items-center gap-4">
        <div className="flex min-w-[14rem] flex-1 items-center gap-3">
          <span aria-hidden className="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl border border-rail-on bg-rail-hover" style={{ color: "var(--hero-alert)" }}><Gift size={24} /></span>
          <h1><Tip text="اعضا، امتیاز، کد تخفیف و تعهدات در بازه‌ی انتخابی.">باشگاه مشتریان</Tip></h1>
        </div>
        <div className="flex flex-wrap gap-2">
          <button type="button" onClick={() => download("/club/liability?format=csv", "club-liability.csv")} className={cn(action, "border border-rail-on bg-rail-hover hover:bg-rail-on")}>
            <Download size={16} aria-hidden /> گزارش تعهدات (CSV)
          </button>
          <Link href="/club-admin/in-person" className={cn(action, "bg-rail-fg shadow-md hover:-translate-y-0.5")} style={{ color: "var(--hero-a)" }}>
            <Store size={16} aria-hidden /> ثبت فروش حضوری
          </Link>
        </div>
      </div>

      <div className="relative mt-4 flex flex-wrap items-stretch gap-4">
        {has && <dl className="contents">
          <div className={cn(glass, "basis-full md:min-w-[15rem] md:basis-auto md:pe-10")}>
            <dt className="text-xs">درآمد از اعضا</dt>
            <dd className="mt-1 text-[31px] font-bold leading-10" style={{ color: "var(--hero-alert)" }}>{money(data.member_revenue)}</dd>
          </div>
          <div className={cn(glass, "flex-1 md:min-w-[11rem] md:flex-none")}>
            <dt className="text-xs">سهم از کل فروش</dt>
            <dd className="mt-1 text-xl font-bold leading-8">{pct(data.member_revenue_share)}</dd>
            <dd aria-hidden className="mt-1 h-1 overflow-hidden rounded-full bg-rail-on"><span className="block h-full rounded-full" style={{ width: `${share}%`, background: "var(--hero-alert)" }} /></dd>
          </div>
          <div className={cn(glass, "flex-1 md:min-w-[9rem] md:flex-none")}>
            <dt className="flex items-center gap-1.5 text-xs"><Users size={14} aria-hidden /> عضو فعال</dt>
            <dd className="mt-1 text-xl font-bold leading-8">{count(data.active_members)}</dd>
          </div>
        </dl>}
        <div className="ms-auto inline-flex max-w-full gap-1 self-end overflow-x-auto rounded-lg bg-rail-hover p-1" role="group" aria-label="بازه">
          {RANGES.map((r) => (
            <button key={r.days} type="button" aria-pressed={days === r.days} onClick={() => onDays(r.days)} aria-label={`${faDigits(r.days)} روز اخیر`}
              className={cn("min-h-8 whitespace-nowrap rounded-md px-4 text-[13px] transition", days === r.days ? "bg-rail-fg font-bold shadow-sm" : "hover:bg-rail-on")}
              style={days === r.days ? { color: "var(--hero-a)" } : undefined}>{r.label}</button>
          ))}
        </div>
      </div>
    </header>
  );
}
