"use client";
// نشانگر: configurable dashboard (order / hide per user, publish default for everyone).
import { useEffect, useState } from "react";
import Link from "next/link";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { faDigits, money } from "@/lib/fa";
import { Button, Card } from "@/components/ui";
import Filters, { qs, type Params } from "@/components/analytics/filters";

const pct = (v?: number | null) => (v == null ? "—" : `${faDigits(Math.round(v * 100))}٪`);
const days = (v?: number | null) => (v == null ? "—" : `${faDigits(Math.round(v * 10) / 10)} روز`);
const Rows = ({ rows }: { rows: [string, string][] }) => <ul className="space-y-1 text-sm">{rows.length ? rows.map(([a, b], i) => <li key={i} className="flex justify-between"><span>{a}</span><b>{b}</b></li>) : <li className="text-stone-500">—</li>}</ul>;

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
      case "incoming": return <Rows rows={[["تعداد", faDigits(d.incoming.count)], ["مبلغ", money(d.incoming.amount, true)], ["موفق‌شده تا امروز", faDigits(d.incoming.won)]]} />;
      case "incoming_by_owner": return <Rows rows={d.incoming_by_owner.map((x: any) => [x.user, faDigits(x.count)])} />;
      case "incoming_by_stage": return <Rows rows={d.incoming_by_stage.map((x: any) => [x.stage, faDigits(x.count)])} />;
      case "activities_by_type": return <Rows rows={d.activities_by_type.map((x: any) => [x.type, faDigits(x.done)])} />;
      case "active_users": return <Rows rows={d.active_users.map((x: any) => [x.user, faDigits(x.done)])} />;
      case "won": return <Rows rows={[["تعداد", faDigits(d.won.count)], ["مبلغ", money(d.won.amount, true)]]} />;
      case "best_sellers": return <Rows rows={d.best_sellers.map((x: any) => [x.user, `${faDigits(x.count)} · ${money(x.amount, true)}`])} />;
      case "conversion": return <Rows rows={[["نرخ تبدیل", pct(d.conversion.rate)], ["میانه‌ی سرعت", days(d.conversion.speed_median)], ["میانگین سرعت", days(d.conversion.speed_mean)]]} />;
      case "best_sources": return <Rows rows={d.best_sources.map((x: any) => [x.source, `${pct(x.share)} · تبدیل ${pct(x.conversion)}`])} />;
      case "lost": return <Rows rows={[["تعداد", faDigits(d.lost.count)], ["مبلغ", money(d.lost.amount, true)]]} />;
      case "loss_reasons": return <Rows rows={d.loss_reasons.map((x: any) => [x.reason, faDigits(x.count)])} />;
      case "unhappy": return <p className="text-sm text-stone-500">{d.unhappy.available ? "" : "با فعال‌شدن نظرسنجی‌ها (ماژول ۱۲) نمایش داده می‌شود."}</p>;
      case "health": return <Rows rows={[["سالم", faDigits(d.health.green ?? 0)], ["نیازمند توجه", faDigits(d.health.amber ?? 0)], ["در خطر", faDigits(d.health.red ?? 0)]]} />;
      case "overdue": return <Rows rows={d.overdue.map((x: any) => [x.user, faDigits(x.count)])} />;
      case "club": return <Rows rows={[["امتیاز صادرشده", faDigits(d.club.issued)], ["مصرف‌شده", faDigits(d.club.redeemed)], ["منقضی", faDigits(d.club.expired)], ["اعضای جدید", faDigits(d.club.new_members)]]} />;
      case "channels": return <Rows rows={d.channels.map((x: any) => [x.channel, money(x.net, true)])} />;
      case "goals": return <ul className="space-y-2 text-sm">{d.goals.length ? d.goals.map((g: any) => <li key={g.id}><div className="flex justify-between"><span>{g.name}</span><b>{pct(g.ratio)}</b></div><div className="relative h-2 rounded bg-stone-200"><div className={`h-2 rounded ${g.behind ? "bg-amber-500" : "bg-green-600"}`} style={{ width: `${Math.min(100, (g.ratio ?? 0) * 100)}%` }} /><i className="absolute top-[-2px] h-3 w-0.5 bg-stone-700" style={{ insetInlineStart: `${Math.min(100, g.elapsed_share * 100)}%` }} /></div></li>) : <li className="text-stone-500">هدفی تعریف نشده.</li>}</ul>;
    }
  }
  return (
    <div className="max-w-6xl space-y-4">
      <div className="flex flex-wrap items-center gap-3"><h1 className="text-xl font-bold">نشانگر</h1><Link href="/analytics/goals" className="text-sm text-brand">اهداف</Link><Link href="/analytics/reports/incoming" className="text-sm text-brand">گزارش‌ها</Link>
        <Button variant="ghost" onClick={() => setEdit(!edit)}>{edit ? "پایان ویرایش" : "شخصی‌سازی"}</Button>{edit && <Button variant="ghost" onClick={() => save({ order, hidden }, true)}>انتشار به‌عنوان پیش‌فرض همه</Button>}</div>
      <Filters value={p} onChange={setP} />
      {d?.amount_hidden && <p className="text-xs text-amber-700">مبلغ معاملات سایر همکاران برای شما نمایش داده نمی‌شود.</p>}
      <div className="grid gap-3 md:grid-cols-2 lg:grid-cols-3">
        {order.filter((k) => edit || !hidden.includes(k)).map((k) => { const w = widgets.find((x) => x.key === k); if (!w) return null; return (
          <Card key={k} className={`space-y-2 ${hidden.includes(k) ? "opacity-50" : ""}`}>
            <div className="flex items-center gap-1"><h2 className="text-sm font-medium">{w.title}</h2><span title={w.info} aria-label={w.info} className="cursor-help text-xs text-stone-400">ⓘ</span>
              <Link href={`/analytics/reports/${w.report === "goals" ? "incoming" : w.report}?${qs(p)}`} className="ms-auto text-xs text-brand print:hidden">گزارش</Link></div>
            {body(k)}
            {edit && <div className="flex gap-1 text-xs"><button onClick={() => move(k, -1)}>↑</button><button onClick={() => move(k, 1)}>↓</button><button onClick={() => toggle(k)}>{hidden.includes(k) ? "نمایش" : "پنهان"}</button></div>}
          </Card>); })}
      </div>
    </div>
  );
}
