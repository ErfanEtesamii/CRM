import Link from "next/link";
import { Download, Gift, Store } from "lucide-react";
import { download } from "@/lib/api";
import { faDigits, money } from "@/lib/fa";
import { Num, Tip, cn } from "@/components/ui";
import { count, pct } from "./shared";

const RANGES = [{ days: 7, label: "۷ روز" }, { days: 30, label: "۳۰ روز" }, { days: 90, label: "۹۰ روز" }, { days: 365, label: "یک سال" }];
const action = "inline-flex min-h-10 items-center gap-2 rounded-md px-4 text-sm font-bold transition duration-150 active:scale-[.98]";

/** Banner in the brand gradient: title, date range, the two actions and the headline figure of the range. */
export function Hero({ days, onDays, data }: { days: number; onDays: (d: number) => void; data?: any }) {
  return (
    <header className="relative overflow-hidden rounded-2xl p-6 text-rail-fg md:p-8" style={{ background: "linear-gradient(120deg, var(--hero-a), var(--hero-b) 55%, var(--hero-c))" }}>
      <Gift aria-hidden size={210} strokeWidth={1} className="pointer-events-none absolute -bottom-14 end-6 -rotate-12 opacity-[.07]" />
      <div className="relative flex flex-wrap items-start gap-x-6 gap-y-4">
        <div className="min-w-[14rem] flex-1">
          <h1><Tip text="اعضا، امتیاز، کد تخفیف و تعهدات در بازه‌ی انتخابی.">باشگاه مشتریان</Tip></h1>
          {data && data.active_members > 0 && <p className="mt-2 text-sm">
            درآمد از اعضا <Num className="mx-1 text-[31px] font-bold">{money(data.member_revenue)}</Num>
            <span className="block sm:ms-1 sm:inline">({pct(data.member_revenue_share)} از کل فروش، {count(data.active_members)} عضو فعال)</span>
          </p>}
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
      <div className="relative mt-5 inline-flex max-w-full gap-1 overflow-x-auto rounded-lg bg-rail-hover p-1" role="group" aria-label="بازه">
        {RANGES.map((r) => (
          <button key={r.days} type="button" aria-pressed={days === r.days} onClick={() => onDays(r.days)} aria-label={`${faDigits(r.days)} روز اخیر`}
            className={cn("min-h-8 whitespace-nowrap rounded-md px-4 text-[13px] transition", days === r.days ? "bg-rail-fg font-bold shadow-sm" : "opacity-80 hover:bg-rail-on hover:opacity-100")}
            style={days === r.days ? { color: "var(--hero-a)" } : undefined}>{r.label}</button>
        ))}
      </div>
    </header>
  );
}
