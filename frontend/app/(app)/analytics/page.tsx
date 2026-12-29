"use client";
// نشانگر: configurable dashboard (order / hide per user, publish default for everyone).
import { useEffect, useState } from "react";
import Link from "next/link";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft } from "lucide-react";
import { api } from "@/lib/api";
import { faDigits, money } from "@/lib/fa";
import { Button, CardSkeleton, Num, Tip, cn } from "@/components/ui";
import { PageHeader } from "@/components/ui/page-header";
import Filters, { qs, type Params } from "@/components/analytics/filters";

const pct = (v?: number | null) => (v == null ? "—" : `${faDigits(Math.round(v * 100))}٪`);
const days = (v?: number | null) => (v == null ? "—" : `${faDigits(Math.round(v * 10) / 10)} روز`);
const TOP = 5;
/** shown as figures in the top band instead of as cards of their own */
const HERO = ["incoming", "won", "lost", "conversion"];
const Empty = () => <p className="text-sm text-hint">در این بازه موردی ثبت نشده.</p>;
const Rows = ({ rows }: { rows: [string, string][] }) => rows.length ? <ul className="flex flex-1 flex-col justify-evenly divide-y divide-line text-sm">{rows.map(([a, b], i) => <li key={i} className="flex items-center justify-between gap-3 py-1.5"><span className="truncate text-hint">{a}</span><b><Num>{b}</Num></b></li>)}</ul> : <Empty />;
// ranked list: name, proportional bar and figure on one line, top 5
const Bars = ({ rows }: { rows: [string, number][] }) => {
  const top = rows.slice(0, TOP), max = Math.max(1, ...top.map((r) => r[1]));
  if (!top.length) return <Empty />;
  return (
    <ul className="flex flex-1 flex-col justify-evenly gap-1 text-[13px]">
      {top.map(([a, n], i) => (
        <li key={i} className="grid min-h-7 grid-cols-[minmax(0,7.5rem)_1fr_auto] items-center gap-3">
          <span className="truncate" title={a}>{a}</span>
          <span className="h-1.5 overflow-hidden rounded-full bg-ov8"><span className="block h-full rounded-full" style={{ width: `${Math.max(2, (n / max) * 100)}%`, background: "linear-gradient(to left, var(--bar-a), var(--bar-b))" }} /></span>
          <b className="num min-w-8 text-end">{faDigits(n)}</b>
        </li>
      ))}
      {rows.length > top.length && <li className="text-xs text-hint">و {faDigits(rows.length - top.length)} مورد دیگر در گزارش کامل</li>}
    </ul>
  );
};
const HEALTH: [string, string, string][] = [["green", "سالم", "bg-success-solid"], ["amber", "نیازمند توجه", "bg-warning"], ["red", "در خطر", "bg-danger-solid"]];
function Health({ data }: { data: Record<string, number> }) {
  const total = HEALTH.reduce((a, [k]) => a + (data[k] ?? 0), 0);
  if (!total) return <Empty />;
  return (
    <div className="flex flex-1 flex-col justify-center gap-3 text-[13px]">
      <div className="flex h-2.5 gap-0.5 overflow-hidden rounded-full" aria-hidden>{HEALTH.map(([k, , c]) => !!data[k] && <span key={k} className={c} style={{ flexGrow: data[k] }} />)}</div>
      <ul className="flex flex-wrap justify-between gap-x-4 gap-y-1">{HEALTH.map(([k, label, c]) => <li key={k} className="flex items-center gap-1.5"><i className={cn("h-2 w-2 rounded-full", c)} aria-hidden /><span className="text-hint">{label}</span><b className="num">{faDigits(data[k] ?? 0)}</b></li>)}</ul>
    </div>
  );
}
/** widgets with nothing to show get no card, only their name in one line under the grid */
function isEmpty(k: string, d: any) {
  if (k === "unhappy") return !d.unhappy.items?.length;
  if (k === "health") return !HEALTH.some(([h]) => d.health[h]);
  if (k === "club") return !Object.values(d.club).some(Boolean);
  return Array.isArray(d[k]) && !d[k].length;
}
/** rough card height in rows, to balance the columns */
function weight(k: string, d: any) {
  if (k === "health") return 4;
  if (k === "club") return 6;
  const n = k === "unhappy" ? d.unhappy.items.length : d[k]?.length ?? 2;
  return 2 + Math.min(n, TOP) + (n > TOP ? 1 : 0);
}
/** tallest first into the shortest column; inside a column, and across columns, the user's order is kept */
function balance(keys: string[], d: any, count: number) {
  const cols = Array.from({ length: Math.min(count, keys.length) }, () => ({ h: 0, keys: [] as string[] }));
  for (const k of [...keys].sort((a, b) => weight(b, d) - weight(a, d))) {
    const c = cols.reduce((a, b) => (b.h < a.h ? b : a));
    c.keys.push(k); c.h += weight(k, d);
  }
  const at = (k: string) => keys.indexOf(k);
  return cols.map((c) => c.keys.sort((a, b) => at(a) - at(b))).sort((a, b) => at(a[0]) - at(b[0]));
}
function useColumns() {
  const [n, setN] = useState(1);
  useEffect(() => {
    const check = () => setN(window.innerWidth >= 1680 ? 4 : window.innerWidth >= 1180 ? 3 : window.innerWidth >= 768 ? 2 : 1);
    check(); window.addEventListener("resize", check);
    return () => window.removeEventListener("resize", check);
  }, []);
  return n;
}
type Figure = { key: string; label: string; value: string; hint: string; report: string; alert?: boolean };
/** the headline figures in one gradient band; each one opens its report */
function Hero({ figures, params }: { figures: Figure[]; params: string }) {
  if (!figures.length) return null;
  return (
    <div className="flex flex-wrap gap-px overflow-hidden rounded-2xl text-[var(--rail-fg)]" style={{ background: "linear-gradient(to left, var(--hero-a), var(--hero-b) 55%, var(--hero-c))" }}>
      {figures.map((f) => (
        <Link key={f.key} href={`/analytics/reports/${f.report}?${params}`} className="flex min-w-0 flex-[1_1_9.5rem] flex-col px-5 py-3.5 transition hover:bg-rail-hover" style={{ boxShadow: "0 0 0 1px var(--rail-hover)" }}>
          <span className="text-xs opacity-75">{f.label}</span>
          <span className="num text-2xl font-bold leading-10" style={f.alert ? { color: "var(--hero-alert)" } : undefined}>{f.value}</span>
          <span className="text-xs opacity-75">{f.hint}</span>
        </Link>
      ))}
    </div>
  );
}
export default function Dashboard() {
  const qc = useQueryClient();
  const [p, setP] = useState<Params>({ period: "this_month", granularity: "month" });
  const [edit, setEdit] = useState(false);
  const [layout, setLayout] = useState<{ order: string[]; hidden: string[] } | null>(null);
  const cat = useQuery<any>({ queryKey: ["an-cat"], queryFn: () => api("/analytics/catalog") });
  const lay = useQuery<any>({ queryKey: ["an-layout"], queryFn: () => api("/analytics/dashboard/layout") });
  const q = useQuery<any>({ queryKey: ["an-dash", p], queryFn: () => api(`/analytics/dashboard?${qs({ ...p, pipeline_id: p.pipeline_ids ?? "", user_id: p.user_ids ?? "" })}`), enabled: p.period !== "custom" || !!(p.start && p.end) });
  useEffect(() => { if (lay.data) setLayout(lay.data.layout); }, [lay.data]);
  const widgets: any[] = cat.data?.widgets ?? [];
  const order = layout ? [...layout.order, ...widgets.map((w) => w.key).filter((k) => !layout.order.includes(k))] : widgets.map((w) => w.key);
  const hidden = layout?.hidden ?? [];
  const d = q.data?.data;
  const columns = useColumns();
  async function save(next: { order: string[]; hidden: string[] }, publish = false) { setLayout(next); await api(publish ? "/analytics/dashboard/layout/publish" : "/analytics/dashboard/layout", { method: publish ? "POST" : "PUT", json: next }); qc.invalidateQueries({ queryKey: ["an-layout"] }); }
  const move = (k: string, dir: number) => { const o = [...order]; const i = o.indexOf(k); const j = i + dir; if (j < 0 || j >= o.length) return; [o[i], o[j]] = [o[j], o[i]]; save({ order: o, hidden }); };
  const toggle = (k: string) => save({ order, hidden: hidden.includes(k) ? hidden.filter((x) => x !== k) : [...hidden, k] });

  function body(k: string) {
    if (!d) return null;
    switch (k) {
      case "incoming": return <Rows rows={[["تعداد", faDigits(d.incoming.count)], ["مبلغ", money(d.incoming.amount)], ["موفق‌شده تا امروز", faDigits(d.incoming.won)]]} />;
      case "incoming_by_owner": return <Bars rows={d.incoming_by_owner.map((x: any) => [x.user, x.count])} />;
      case "incoming_by_stage": return <Bars rows={d.incoming_by_stage.map((x: any) => [x.stage, x.count])} />;
      case "activities_by_type": return <Bars rows={d.activities_by_type.map((x: any) => [x.type, x.done])} />;
      case "active_users": return <Bars rows={d.active_users.map((x: any) => [x.user, x.done])} />;
      case "won": return <Rows rows={[["تعداد", faDigits(d.won.count)], ["مبلغ", money(d.won.amount)]]} />;
      case "best_sellers": return <Rows rows={d.best_sellers.map((x: any) => [x.user, `${faDigits(x.count)} | ${money(x.amount)}`])} />;
      case "conversion": return <Rows rows={[["نرخ تبدیل", pct(d.conversion.rate)], ["میانه‌ی سرعت", days(d.conversion.speed_median)], ["میانگین سرعت", days(d.conversion.speed_mean)]]} />;
      case "best_sources": return <Rows rows={d.best_sources.map((x: any) => [x.source, `${pct(x.share)} | تبدیل ${pct(x.conversion)}`])} />;
      case "lost": return <Rows rows={[["تعداد", faDigits(d.lost.count)], ["مبلغ", money(d.lost.amount)]]} />;
      case "loss_reasons": return <Bars rows={d.loss_reasons.map((x: any) => [x.reason, x.count])} />;
      case "unhappy": return <Bars rows={(d.unhappy.items ?? []).map((x: any) => [x.user, x.count])} />;
      case "health": return <Health data={d.health} />;
      case "overdue": return <Bars rows={d.overdue.map((x: any) => [x.user, x.count])} />;
      case "club": return <Rows rows={[["امتیاز صادرشده", faDigits(d.club.issued)], ["مصرف‌شده", faDigits(d.club.redeemed)], ["منقضی", faDigits(d.club.expired)], ["اعضای جدید", faDigits(d.club.new_members)]]} />;
      case "channels": return <Rows rows={d.channels.map((x: any) => [x.channel, money(x.net)])} />;
      case "goals": return <ul className="space-y-2 text-sm">{d.goals.length ? d.goals.map((g: any) => <li key={g.id}><div className="flex justify-between"><span>{g.name}</span><b>{pct(g.ratio)}</b></div><div className="relative h-2 rounded bg-card2"><div className={`h-2 rounded ${g.behind ? "bg-warning" : "bg-success-solid"}`} style={{ width: `${Math.min(100, (g.ratio ?? 0) * 100)}%` }} /><i className="absolute top-[-2px] h-3 w-0.5 bg-card2" style={{ insetInlineStart: `${Math.min(100, g.elapsed_share * 100)}%` }} /></div></li>) : <li className="text-hint">هدفی تعریف نشده.</li>}</ul>;
    }
  }
  const overdueTotal = (d?.overdue ?? []).reduce((a: number, x: any) => a + x.count, 0);
  const shown = order.filter((k) => widgets.some((w) => w.key === k) && (edit || !hidden.includes(k)));
  const figures: Figure[] = !d ? [] : ([
    { key: "incoming", label: "معاملات ورودی", value: faDigits(d.incoming.count), hint: `${money(d.incoming.amount)}، ${faDigits(d.incoming.won)} موفق تا امروز`, report: "incoming" },
    { key: "won", label: "فروش موفق", value: faDigits(d.won.count), hint: money(d.won.amount), report: "sales" },
    { key: "lost", label: "معاملات ناموفق", value: faDigits(d.lost.count), hint: money(d.lost.amount), report: "lost" },
    { key: "conversion", label: "نرخ تبدیل", value: pct(d.conversion.rate), hint: `سرعت: میانه ${days(d.conversion.speed_median)}، میانگین ${days(d.conversion.speed_mean)}`, report: "conversion" },
    { key: "overdue", label: "فعالیت عقب‌افتاده", value: faDigits(overdueTotal), hint: overdueTotal ? "نیازمند پیگیری" : "موردی نمانده", report: "activities", alert: overdueTotal > 0 },
  ] as Figure[]).filter((f) => shown.includes(f.key));
  const cards = d ? shown.filter((k) => !HERO.includes(k) && !isEmpty(k, d)) : [];
  const empty = d ? shown.filter((k) => !HERO.includes(k) && isEmpty(k, d)) : [];
  const find = (k: string) => widgets.find((x) => x.key === k);
  const href = (w: any) => `/analytics/reports/${w.report === "goals" ? "incoming" : w.report}?${qs(p)}`;
  const card = (k: string) => { const w = find(k); return (
    <section key={k} className={cn("flex flex-[1_0_auto] flex-col gap-2.5 rounded-2xl border border-line bg-card p-4", hidden.includes(k) && "opacity-50")}>
      <div className="flex items-center gap-2"><h2 className="text-sm font-bold"><Tip text={w.info}>{w.title}</Tip></h2>
        <Link href={href(w)} className="ms-auto inline-flex items-center gap-1 text-xs font-medium text-hint hover:text-brand print:hidden">گزارش<ArrowLeft size={12} aria-hidden /></Link></div>
      {body(k)}
      {edit && <div className="flex gap-3 border-t border-line pt-2 text-xs"><button aria-label="بالاتر" onClick={() => move(k, -1)}>↑</button><button aria-label="پایین‌تر" onClick={() => move(k, 1)}>↓</button><button onClick={() => toggle(k)}>{hidden.includes(k) ? "نمایش" : "پنهان"}</button></div>}
    </section>); };
  const tab = "rounded-md px-3 py-1 text-sm transition";
  return (
    <div className="space-y-3">
      <PageHeader className="mb-0" title="نشانگر" description="خلاصه‌ی فروش، فعالیت‌ها و عملکرد تیم در بازه‌ی انتخابی."
        note={<nav className="inline-flex gap-1 rounded-lg bg-ov p-0.5"><span aria-current="page" className={cn(tab, "bg-card font-bold text-text")}>نشانگر</span>
          <Link href="/analytics/reports/incoming" className={cn(tab, "text-hint hover:text-text")}>گزارش‌ها</Link>
          <Link href="/analytics/goals" className={cn(tab, "text-hint hover:text-text")}>اهداف</Link></nav>}
        actions={<><Filters compact value={p} onChange={setP} /><Button variant="outline" onClick={() => setEdit(!edit)}>{edit ? "پایان ویرایش" : "شخصی‌سازی"}</Button>{edit && <Button variant="secondary" onClick={() => save({ order, hidden }, true)}>انتشار برای همه</Button>}</>} />
      {d?.amount_hidden && <p className="text-xs text-warning">مبلغ معاملات سایر همکاران برای شما نمایش داده نمی‌شود.</p>}
      {!d && <CardSkeleton n={4} />}
      {/* editing shows every widget in its saved order, so the arrows do what they say */}
      {edit ? <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3 min-[1680px]:grid-cols-4">{d && shown.map(card)}</div> : <>
        <Hero figures={figures} params={qs(p)} />
        {cards.length > 0 && <div className="flex items-stretch gap-3">
          {balance(cards, d, columns).map((col) => <div key={col[0]} className="flex min-w-0 flex-1 flex-col gap-3">{col.map(card)}</div>)}
        </div>}
        {empty.length > 0 && <p className="flex flex-wrap items-center gap-2 text-xs text-hint">بدون داده در این بازه:
          {empty.map((k) => <Link key={k} href={href(find(k))} className="rounded-full border border-line bg-card px-2.5 py-0.5 hover:text-brand">{find(k).title}</Link>)}</p>}
      </>}
    </div>
  );
}
