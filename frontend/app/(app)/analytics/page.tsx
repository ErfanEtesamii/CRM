"use client";
// نشانگر: configurable dashboard (order / hide per user, publish default for everyone).
import { useEffect, useState } from "react";
import Link from "next/link";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, ArrowLeft, Percent, TrendingUp, Wallet } from "lucide-react";
import { api } from "@/lib/api";
import { faDigits, money } from "@/lib/fa";
import { Button, Card, CardSkeleton, Num, Tabs } from "@/components/ui";
import { PageHeader } from "@/components/ui/page-header";
import Filters, { qs, type Params } from "@/components/analytics/filters";

const pct = (v?: number | null) => (v == null ? "—" : `${faDigits(Math.round(v * 100))}٪`);
const days = (v?: number | null) => (v == null ? "—" : `${faDigits(Math.round(v * 10) / 10)} روز`);
const Rows = ({ rows }: { rows: [string, string][] }) => <ul className="divide-y divide-line text-sm">{rows.length ? rows.map(([a, b], i) => <li key={i} className="flex items-center justify-between gap-3 py-2"><span className="text-hint">{a}</span><b><Num>{b}</Num></b></li>) : <li className="py-2 text-hint">در این بازه موردی ثبت نشده.</li>}</ul>
// ranked list with a proportional bar (amber), top 8
const Bars = ({ rows }: { rows: [string, number][] }) => {
  const top = rows.slice(0, 8), max = Math.max(1, ...top.map((r) => r[1]));
  if (!top.length) return <p className="py-2 text-sm text-hint">در این بازه موردی ثبت نشده.</p>;
  return (
    <ul className="space-y-2.5 text-sm">
      {top.map(([a, n], i) => (
        <li key={i}>
          <div className="mb-1 flex justify-between gap-3"><span className="truncate">{a}</span><b className="num">{faDigits(n)}</b></div>
          <div className="h-2 overflow-hidden rounded-full bg-ov8"><div className="h-full rounded-full" style={{ width: `${(n / max) * 100}%`, background: "linear-gradient(270deg, var(--accent), var(--purple))" }} /></div>
        </li>
      ))}
      {rows.length > top.length && <li className="text-xs text-hint">و {faDigits(rows.length - top.length)} مورد دیگر در گزارش کامل</li>}
    </ul>
  );
};;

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
      case "unhappy": return <p className="text-sm text-hint">{d.unhappy.available ? "" : "با فعال‌شدن نظرسنجی‌ها (ماژول ۱۲) نمایش داده می‌شود."}</p>;
      case "health": return <Rows rows={[["سالم", faDigits(d.health.green ?? 0)], ["نیازمند توجه", faDigits(d.health.amber ?? 0)], ["در خطر", faDigits(d.health.red ?? 0)]]} />;
      case "overdue": return <Bars rows={d.overdue.map((x: any) => [x.user, x.count])} />;
      case "club": return <Rows rows={[["امتیاز صادرشده", faDigits(d.club.issued)], ["مصرف‌شده", faDigits(d.club.redeemed)], ["منقضی", faDigits(d.club.expired)], ["اعضای جدید", faDigits(d.club.new_members)]]} />;
      case "channels": return <Rows rows={d.channels.map((x: any) => [x.channel, money(x.net)])} />;
      case "goals": return <ul className="space-y-2 text-sm">{d.goals.length ? d.goals.map((g: any) => <li key={g.id}><div className="flex justify-between"><span>{g.name}</span><b>{pct(g.ratio)}</b></div><div className="relative h-2 rounded bg-card2"><div className={`h-2 rounded ${g.behind ? "bg-warning" : "bg-success-solid"}`} style={{ width: `${Math.min(100, (g.ratio ?? 0) * 100)}%` }} /><i className="absolute top-[-2px] h-3 w-0.5 bg-card2" style={{ insetInlineStart: `${Math.min(100, g.elapsed_share * 100)}%` }} /></div></li>) : <li className="text-hint">هدفی تعریف نشده.</li>}</ul>;
    }
  }
  return (
    <div className="space-y-5">
      <PageHeader title="نشانگر" description="خلاصه‌ی فروش، فعالیت‌ها و عملکرد تیم در بازه‌ی انتخابی."
        tabs={<div className="flex flex-wrap items-center gap-2"><Tabs value="dash" onChange={() => {}} items={[{ key: "dash", label: "نشانگر" }]} />
          <Link href="/analytics/reports/incoming" className="rounded-md px-3 py-2 text-sm text-hint hover:bg-ov hover:text-text">گزارش‌ها</Link>
          <Link href="/analytics/goals" className="rounded-md px-3 py-2 text-sm text-hint hover:bg-ov hover:text-text">اهداف</Link></div>}
        actions={<><Button variant="outline" onClick={() => setEdit(!edit)}>{edit ? "پایان ویرایش" : "شخصی‌سازی"}</Button>{edit && <Button variant="secondary" onClick={() => save({ order, hidden }, true)}>انتشار برای همه</Button>}</>} />
      <Filters value={p} onChange={setP} />
      {d?.amount_hidden && <p className="text-xs text-warning">مبلغ معاملات سایر همکاران برای شما نمایش داده نمی‌شود.</p>}
      {d ? (
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          {([["معاملات ورودی", faDigits(d.incoming.count), `مبلغ ${money(d.incoming.amount)}`, "bg-brand-soft text-brand", Wallet], ["فروش موفق", faDigits(d.won.count), money(d.won.amount), "bg-success-soft text-success", TrendingUp], ["نرخ تبدیل", pct(d.conversion.rate), `میانه‌ی سرعت ${days(d.conversion.speed_median)}`, "bg-info-soft text-info", Percent], ["فعالیت‌های عقب‌افتاده", faDigits((d.overdue ?? []).reduce((a: number, x: any) => a + x.count, 0)), "نیازمند پیگیری", "bg-danger-soft text-danger", AlertTriangle]] as const).map(([l, v, sub, tone, Icon]) => (
            <div key={l} className="group relative overflow-hidden rounded-2xl border border-line bg-card p-5 shadow-sm transition duration-200 hover:-translate-y-0.5 hover:shadow-md">
              <span className={`absolute -left-6 -top-6 h-24 w-24 rounded-full opacity-60 blur-2xl ${tone.split(" ")[0]}`} aria-hidden />
              <div className="relative flex items-start justify-between gap-3">
                <div><div className="text-sm text-hint">{l}</div><div className="mt-2 text-3xl font-black num">{v}</div><div className="mt-1 text-xs text-hint num">{sub}</div></div>
                <span className={`flex h-11 w-11 shrink-0 items-center justify-center rounded-xl ${tone}`} aria-hidden><Icon size={22} /></span>
              </div>
            </div>))}
        </div>
      ) : <CardSkeleton n={4} />}
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {order.filter((k) => edit || !hidden.includes(k)).map((k) => { const w = widgets.find((x) => x.key === k); if (!w) return null; return (
          <Card key={k} className={`space-y-3 transition hover:shadow-md ${hidden.includes(k) ? "opacity-50" : ""}`}>
            <div className="flex items-center gap-2 border-b border-line pb-3"><span className="h-5 w-1 rounded-full bg-accent" aria-hidden /><h2 className="text-sm font-extrabold">{w.title}</h2><span title={w.info} aria-label={w.info} className="flex h-4 w-4 cursor-help items-center justify-center rounded-full border border-line text-[10px] text-hint">i</span>
              <Link href={`/analytics/reports/${w.report === "goals" ? "incoming" : w.report}?${qs(p)}`} className="ms-auto inline-flex items-center gap-1 rounded-full bg-ov px-3 py-1 text-xs font-medium text-brand transition hover:bg-brand-soft print:hidden">گزارش<ArrowLeft size={12} aria-hidden /></Link></div>
            {body(k)}
            {edit && <div className="flex gap-1 text-xs"><button onClick={() => move(k, -1)}>↑</button><button onClick={() => move(k, 1)}>↓</button><button onClick={() => toggle(k)}>{hidden.includes(k) ? "نمایش" : "پنهان"}</button></div>}
          </Card>); })}
      </div>
    </div>
  );
}
