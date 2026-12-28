"use client";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import ReactECharts from "echarts-for-react";
import { AlarmClock, Banknote, CalendarClock, PackageCheck, ShoppingBag, TrendingUp } from "lucide-react";
import { api } from "@/lib/api";
import { faDigits, money } from "@/lib/fa";
import { jDate } from "@/lib/jalali";
import { axes, baseOption, resolveColors } from "@/components/charts/theme";
import { Card, Empty, ListSkeleton, Num, Select, cn } from "@/components/ui";
import { colorOf, SourceDot, Stat } from "./shared";

function Change({ now, before }: { now: number; before: number }) {
  if (!before) return <span>دوره‌ی قبل بدون داده</span>;
  const p = Math.round(((now - before) / before) * 100);
  return <span className={p >= 0 ? "text-success" : "text-danger"}>{p >= 0 ? "▲" : "▼"} {faDigits(Math.abs(p))}٪ نسبت به دوره‌ی قبل</span>;
}

function Ranking({ rows, empty }: { rows: { name: string; value: number; note?: string }[]; empty: string }) {
  if (!rows.length) return <p className="text-sm text-hint">{empty}</p>;
  const max = Math.max(...rows.map((r) => r.value), 1);
  return (
    <ul className="space-y-3 text-sm">{rows.map((r) => (
      <li key={r.name}>
        <div className="flex items-center justify-between gap-3"><span className="truncate font-medium">{r.name}</span><span className="whitespace-nowrap text-xs text-hint"><Num>{faDigits(r.value)}</Num>{r.note ? `، ${r.note}` : ""}</span></div>
        <div className="mt-1 h-2 overflow-hidden rounded-full bg-ov8"><div className="h-full rounded-full bg-gradient-to-l from-accent to-teal" style={{ width: `${Math.max(4, (r.value / max) * 100)}%` }} /></div>
      </li>
    ))}</ul>
  );
}

export default function Dashboard({ onOpen }: { onOpen: (tab: string, stage?: string) => void }) {
  const [days, setDays] = useState(30);
  const q = useQuery<any>({ queryKey: ["ordersync-dashboard", days], queryFn: () => api(`/ordersync/dashboard?days=${days}`), refetchInterval: 30000 });
  if (q.error) return <Empty title="داشبورد بارگذاری نشد" hint={(q.error as Error).message} />;
  const d = q.data;
  if (!d) return <ListSkeleton rows={8} />;
  const colors = resolveColors(d.sources.map((s: any) => colorOf(s.source)));
  const labels = d.daily.map((x: any) => jDate(x.date).slice(5));
  const followups = d.followups.overdue + d.followups.today;

  return (
    <div className="space-y-4">
      <div className="flex justify-end">
        <Select aria-label="بازه‌ی گزارش" value={days} onChange={(e) => setDays(Number(e.target.value))}>{[7, 30, 90, 365].map((n) => <option key={n} value={n}>{faDigits(n)} روز اخیر</option>)}</Select>
      </div>
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
        <Stat icon={ShoppingBag} label="سفارش امروز" value={faDigits(d.today.orders)} hint={money(d.today.revenue)} tone="accent" onClick={() => onOpen("orders")} />
        <Stat icon={PackageCheck} label="سفارش‌های دوره" value={faDigits(d.period.orders)} hint={<Change now={d.period.orders} before={d.previous.orders} />} />
        <Stat icon={Banknote} label="فروش دوره" value={money(d.period.revenue)} hint={<Change now={d.period.revenue} before={d.previous.revenue} />} tone="success" />
        <Stat icon={TrendingUp} label="میانگین هر سفارش" value={money(d.period.average)} tone="info" />
        <Stat icon={AlarmClock} label="پیگیری عقب‌افتاده" value={faDigits(d.followups.overdue)} tone={d.followups.overdue ? "danger" : "success"} onClick={() => onOpen("followups")} />
        <Stat icon={CalendarClock} label="پیگیری‌های تا آخر امروز" value={faDigits(followups)} onClick={() => onOpen("followups")} />
      </div>

      <Card title="مسیر سفارش‌های باز">
        <ol className="grid gap-2 sm:grid-cols-4">{d.stages.map((s: any, i: number) => (
          <li key={s.id}>
            <button onClick={() => onOpen("orders", s.id)} className={cn("w-full rounded-2xl p-4 text-right transition duration-200 hover:-translate-y-0.5 hover:shadow-md", s.count ? "bg-brand-soft" : "bg-ov")}>
              <span className="flex items-center justify-between text-sm font-bold"><span>{s.name}</span><span className="flex h-6 w-6 items-center justify-center rounded-full bg-card text-xs text-hint">{faDigits(i + 1)}</span></span>
              <span className="mt-2 block text-3xl font-black">{faDigits(s.count)}</span>
              <span className="text-xs text-hint">{money(s.amount)}</span>
            </button>
          </li>
        ))}</ol>
      </Card>

      {d.period.orders === 0 ? <Card><Empty title="در این بازه سفارشی نیست" hint="منبع‌ها را در «پنل API» فعال کنید یا یک سفارش دستی ثبت کنید." /></Card> : (
        <div className="grid gap-4 xl:grid-cols-3">
          <Card title="سفارش‌های روزانه" className="min-w-0 xl:col-span-2">
            <ReactECharts notMerge style={{ height: 300, width: "100%" }} option={{
              ...baseOption({ legend: true }), color: colors, ...axes({ categories: labels }),
              series: d.sources.map((s: any) => ({ name: s.label, type: "bar", stack: "orders", barMaxWidth: 28, data: d.daily.map((x: any) => x.sources[s.source] ?? 0) })),
            }} />
          </Card>
          <Card title="سهم منبع‌ها" className="min-w-0">
            <ReactECharts notMerge style={{ height: 180, width: "100%" }} option={{
              ...baseOption({ legend: false, tooltipTrigger: "item" }), color: colors,
              series: [{ type: "pie", radius: ["58%", "88%"], label: { show: false }, data: d.sources.map((s: any) => ({ name: s.label, value: s.count })) }],
            }} />
            <ul className="mt-3 space-y-2 text-sm">{d.sources.map((s: any) => (
              <li key={s.source} className="flex items-center gap-2"><SourceDot source={s.source} /><span className="flex-1 truncate">{s.label}</span><b>{faDigits(s.count)}</b><span className="w-28 text-left text-xs text-hint">{money(s.revenue)}</span></li>
            ))}</ul>
          </Card>
        </div>
      )}

      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="پرفروش‌ترین محصول‌ها"><Ranking empty="داده‌ای نیست" rows={d.products.map((p: any) => ({ name: p.title, value: p.qty, note: money(p.amount) }))} /></Card>
        <Card title="شهرهای مشتریان"><Ranking empty="شهری ثبت نشده است" rows={d.cities.map((c: any) => ({ name: c.city, value: c.count }))} /></Card>
      </div>
    </div>
  );
}
