// The figures of the club. Whatever narrows the member list is a button and looks like one; plain figures stay flat.
import { useState, type ReactNode } from "react";
import Link from "next/link";
import ReactECharts from "echarts-for-react";
import { ArrowLeft, Coins, Gift, Hourglass, Layers, Megaphone, PiggyBank, Repeat, Ticket, TrendingUp, Trophy, UserPlus, Users, type LucideIcon } from "lucide-react";
import { faDigits, money } from "@/lib/fa";
import { baseOption, resolveColors } from "@/components/charts/theme";
import { Avatar, Button, Empty, Info, Num, Tip, cn } from "@/components/ui";
import { Block, count, pct, pressable, tierColor, tint, type Filter } from "./shared";

type Pick = (patch: Partial<Filter>) => void;

function Kpi({ icon: I, label, value, hint, tone, onClick }: { icon: LucideIcon; label: string; value: ReactNode; hint: string; tone: string; onClick?: () => void }) {
  const color = `var(--${tone})`;
  const body = <>
    {onClick && <ArrowLeft size={13} aria-hidden className="absolute end-2 top-2 text-hint transition group-hover:-translate-x-0.5 group-hover:text-brand" />}
    <span className="flex h-8 w-8 items-center justify-center rounded-full" style={{ color, background: tint(color, 16) }}><I size={16} aria-hidden /></span>
    <span className="num mt-1.5 block text-lg font-bold leading-7">{value}</span>
    <span className="block max-w-full truncate text-xs text-hint">{label}</span>
    <span aria-hidden className="absolute inset-x-4 bottom-0 h-[3px] rounded-t-full" style={{ background: color }} />
  </>;
  const cls = "group relative flex h-full w-full flex-col items-center overflow-hidden rounded-xl border border-line px-2 pb-3 pt-3 text-center shadow-sm";
  const style = { background: `linear-gradient(180deg, ${tint(color, 7)}, transparent 70%), var(--card)` };
  return (
    <div className="h-full [&>span]:block [&>span]:h-full">
      <Tip passive text={hint}>
        {onClick ? <button type="button" onClick={onClick} className={cn(cls, pressable)} style={style}>{body}</button> : <div className={cls} style={style}>{body}</div>}
      </Tip>
    </div>
  );
}

export function Kpis({ x, days, pick }: { x: any; days: number; pick: Pick }) {
  const range = `${faDigits(days)} روز اخیر`;
  return (
    <div className="grid grid-cols-2 gap-2 sm:grid-cols-4 xl:grid-cols-8">
      <Kpi icon={Users} tone="chart-1" label="اعضای فعال" value={count(x.active_members)} hint="دیدن همه‌ی اعضا در فهرست" onClick={() => pick({})} />
      <Kpi icon={UserPlus} tone="chart-3" label="عضو جدید" value={count(x.new_members)} hint={`دیدن عضوهای ${range} در فهرست`} onClick={() => pick({ joined: String(days) })} />
      <Kpi icon={Repeat} tone="chart-5" label="خرید مجدد اعضا" value={pct(x.repeat_rate_members)} hint={`غیرعضوها: ${pct(x.repeat_rate_non_members)}. با کلیک، اعضایی که در ۱۲ ماه دست‌کم دو خرید داشته‌اند دیده می‌شوند.`} onClick={() => pick({ omin: "2" })} />
      <Kpi icon={TrendingUp} tone="chart-2" label="سهم درآمد اعضا" value={pct(x.member_revenue_share)} hint={`از ${money(x.total_revenue)} فروش ${range}`} />
      <Kpi icon={Coins} tone="chart-1" label="امتیاز صادرشده" value={count(x.points_issued)} hint={`امتیاز خرید و پاداش در ${range}`} />
      <Kpi icon={Gift} tone="chart-3" label="امتیاز مصرف‌شده" value={count(x.points_redeemed)} hint={`در ${range}`} />
      <Kpi icon={Hourglass} tone="chart-4" label="امتیاز منقضی" value={count(x.points_expired)} hint={`در ${range}`} />
      <Kpi icon={Ticket} tone="chart-2" label="مصرف کد تخفیف" value={pct(x.coupon_redemption_rate)} hint="نسبت کدهای استفاده‌شده به کدهای صادرشده" />
    </div>
  );
}

/** Donut and legend work as one control: point at either to light the tier up, click to list its members. */
export function Tiers({ rows, selected, pick }: { rows: any[]; selected: string; pick: Pick }) {
  const [hover, setHover] = useState<string | null>(null);
  const total = rows.reduce((a, t) => a + (t.count || 0), 0);
  const family: Record<string, number> = {};
  const tiers = rows.map((t) => { const k = t.segment ?? ""; const i = (family[k] = (family[k] ?? -1) + 1); return { ...t, fill: tierColor(t, i), label: t.segment === "b2b" ? `${t.tier} (سازمانی)` : t.tier }; });
  const focus = tiers.find((t) => t.id === (hover ?? selected));
  const fills = resolveColors(tiers.map((t) => t.fill));
  const choose = (t: any) => pick(selected === t.id ? {} : { tier: t.id });
  return (
    <Block icon={Layers} title="اعضا به تفکیک سطح">
      {total === 0 ? <Empty title="عضوی با سطح مشخص نیست" tip="سطح‌ها را در تنظیمات باشگاه تعریف کنید." action={<Link href="/settings/club"><Button variant="secondary" size="sm">تنظیمات باشگاه</Button></Link>} /> :
        <div className="grid items-center gap-4 sm:grid-cols-[200px_minmax(0,1fr)]">
          <div className="relative mx-auto w-[200px]">
            <ReactECharts style={{ height: 200, width: 200 }}
              onEvents={{ click: (p: any) => choose(tiers[p.dataIndex]), mouseover: (p: any) => setHover(tiers[p.dataIndex]?.id ?? null), mouseout: () => setHover(null) }}
              option={{ ...baseOption({ legend: false, tooltipTrigger: "item" }), tooltip: { show: false },
                series: [{ type: "pie", radius: ["68%", "90%"], padAngle: 2, minAngle: 6, label: { show: false }, emphasis: { scaleSize: 7 },
                  itemStyle: { borderRadius: 5 },
                  data: tiers.map((t, i) => ({ name: t.label, value: t.count, itemStyle: { color: fills[i], opacity: focus && focus.id !== t.id ? 0.35 : 1 } })) }] }} />
            <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
              <span className="num text-2xl font-bold">{count(focus ? focus.count : total)}</span>
              <span className="max-w-[7.5rem] truncate text-xs text-hint">{focus ? focus.label : "همه‌ی اعضا"}</span>
            </div>
          </div>
          <ul className="space-y-1">
            {tiers.map((t) => (
              <li key={t.id}>
                <button type="button" aria-pressed={selected === t.id} onClick={() => choose(t)} onMouseEnter={() => setHover(t.id)} onMouseLeave={() => setHover(null)}
                  className={cn("w-full rounded-lg border px-3 py-2 text-start transition", selected === t.id ? "border-accent bg-brand-soft" : "border-transparent hover:border-line hover:bg-ov")}>
                  <span className="flex items-center gap-2 text-sm">
                    <span aria-hidden className="h-2.5 w-2.5 shrink-0 rounded-full" style={{ background: t.fill }} />
                    <span className="min-w-0 flex-1 truncate font-medium">{t.label}</span>
                    <b>{count(t.count)}</b><span className="w-9 text-end text-xs text-hint">{pct(t.count / total)}</span>
                  </span>
                  <span className="mt-1.5 block h-1 overflow-hidden rounded-full bg-ov8"><span className="block h-full rounded-full transition-all duration-500" style={{ width: `${(t.count / total) * 100}%`, background: t.fill }} /></span>
                </button>
              </li>
            ))}
          </ul>
        </div>}
    </Block>
  );
}

export function Liability({ l, stack }: { l: any; stack?: boolean }) {
  return (
    <Block icon={PiggyBank} className={cn(stack && "flex flex-col")} title={<>تعهد باشگاه <Info text="مجموع چیزی که باشگاه هنوز به اعضا بدهکار است: امتیازهای مصرف‌نشده و موجودی کیف پول." /></>}>
      <dl className={cn("grid gap-3 sm:grid-cols-3", stack && "xl:flex-1 xl:auto-rows-fr xl:grid-cols-1")}>
        {[["امتیاز مصرف‌نشده", count(l.points), false], ["کیف پول", money(l.wallet_rials), false], ["جمع تعهد", money(l.total_rials), true]].map(([label, v, main]) => (
          <div key={label as string} className={cn("flex flex-col justify-center rounded-lg border p-3", main ? "border-accent bg-brand-soft" : "border-line bg-card2")}>
            <dt className="text-xs text-hint">{label}</dt><dd className={cn("mt-1 text-base font-bold", !!main && "text-brand")}><Num>{v as string}</Num></dd>
          </div>))}
      </dl>
    </Block>
  );
}

const MEDALS = ["var(--chart-2)", "var(--chart-6)", "var(--chart-4)"];

export function TopMembers({ rows }: { rows: any[] }) {
  const max = Math.max(1, ...rows.map((m) => m.spend_12m));
  return (
    <Block icon={Trophy} title="برترین اعضا (خرید ۱۲ ماه)">
      <ol className="space-y-2">
        {rows.slice(0, 5).map((m, i) => (
          <li key={m.member_id}>
            <Link href={`/club-admin/members/${m.member_id}`} className={cn("group flex items-center gap-3 rounded-lg border border-line bg-card2 px-3 py-2", pressable)}>
              <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full text-sm font-bold"
                style={i < 3 ? { color: MEDALS[i], background: tint(MEDALS[i], 18), boxShadow: `inset 0 0 0 1.5px ${MEDALS[i]}` } : { color: "var(--hint)" }}>{faDigits(i + 1)}</span>
              <Avatar name={m.name} id={m.member_id} size={36} />
              <span className="min-w-0 flex-1">
                <span className="flex flex-wrap items-baseline justify-between gap-x-3">
                  <span className="truncate text-sm font-bold group-hover:text-brand">{m.name}</span>
                  <span className="text-sm font-bold"><Num>{money(m.spend_12m)}</Num></span>
                </span>
                <span className="mt-1.5 block h-1 overflow-hidden rounded-full bg-ov8"><span className="block h-full rounded-full bg-accent" style={{ width: `${Math.max(2, (m.spend_12m / max) * 100)}%` }} /></span>
              </span>
              <ArrowLeft size={15} aria-hidden className="shrink-0 text-hint transition group-hover:-translate-x-1 group-hover:text-brand" />
            </Link>
          </li>
        ))}
      </ol>
    </Block>
  );
}

export function Campaigns({ rows }: { rows: any[] }) {
  const max = Math.max(1, ...rows.map((c) => c.revenue ?? 0));
  return (
    <Block icon={Megaphone} title="کمپین‌ها">
      <ul className="grid gap-3 text-sm md:grid-cols-2">
        {rows.map((c) => (
          <li key={c.id} className="min-w-0 space-y-2 rounded-lg border border-line bg-card2 p-3">
            <div className="flex items-center justify-between gap-3"><span className="truncate font-bold">{c.name}</span><span className="whitespace-nowrap rounded-full bg-brand-soft px-2.5 text-xs text-brand">استفاده {count(c.redeemed ?? 0)}</span></div>
            <div className="h-1.5 overflow-hidden rounded-full bg-ov8"><div className="h-full rounded-full bg-accent" style={{ width: `${c.revenue ? Math.max(2, (c.revenue / max) * 100) : 0}%` }} /></div>
            <div className="text-xs text-hint">درآمد: <b className="text-text"><Num>{money(c.revenue ?? 0)}</Num></b></div>
          </li>
        ))}
      </ul>
    </Block>
  );
}
