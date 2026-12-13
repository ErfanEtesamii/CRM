"use client";
// Report viewer: chart + table, drill-down on click, axis switch, favourites, XLSX export, print.
import { use, useState } from "react";
import Link from "next/link";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, download } from "@/lib/api";
import { faDigits } from "@/lib/fa";
import { PageHeader } from "@/components/ui/page-header";
import { Button, Card } from "@/components/ui";
import Chart from "@/components/analytics/chart";
import Filters, { qs, type Params } from "@/components/analytics/filters";

const AXIS: Record<string, string> = { time: "زمان", users: "کاربران", product: "گروه محصول", product_time: "محصول در زمان" };
export default function ReportPage({ params }: { params: Promise<{ name: string }> }) {
  const { name } = use(params);
  const qc = useQueryClient();
  const [p, setP] = useState<Params>({ period: "this_month", granularity: "month" });
  const [axis, setAxis] = useState("time");
  const [drill, setDrill] = useState<{ title: string; items: any[] } | null>(null);
  const cat = useQuery<any>({ queryKey: ["an-cat"], queryFn: () => api("/analytics/catalog") });
  const favs = useQuery<any[]>({ queryKey: ["an-favs"], queryFn: () => api("/analytics/favorites") });
  const ready = p.period !== "custom" || !!(p.start && p.end);
  const q = useQuery<any>({ queryKey: ["an-report", name, p, axis], queryFn: () => api(`/analytics/reports/${name}?${qs(p, { axis })}`), enabled: ready });
  const r = q.data;
  const meta = (cat.data?.groups ?? []).flatMap((g: any) => g.reports).find((x: any) => x.key === name);
  async function pick(i: number, series: string) {
    const res = await api<any>(`/analytics/reports/${name}/drill?${qs(p, { axis, bucket: bucketKey(i), series })}`);
    setDrill({ title: `${r.labels[i]} — ${r.series.find((s: any) => s.key === series)?.label ?? ""}`, items: res.items });
  }
  const bucketKey = (i: number) => r?.keys?.[i] ?? String(i);
  async function fav() { const n = window.prompt("نام گزارش ذخیره‌شده"); if (!n) return; await api("/analytics/favorites", { method: "POST", json: { name: n, report: name, filters: { ...p, axis } } }); qc.invalidateQueries({ queryKey: ["an-favs"] }); }
  return (
    <div className="space-y-4">
      <PageHeader className="print:hidden" title={r?.title ?? "گزارش"} description="نمودار را بزنید تا فهرست معاملات همان ستون باز شود."
        actions={<>
          <Button variant="ghost" onClick={fav}>ذخیره در علاقه‌مندی‌ها</Button>
          <Button variant="outline" onClick={() => download(`/analytics/reports/${name}/export?${qs(p, { axis })}`, `report-${name}.xlsx`)}>خروجی اکسل</Button>
          <Button variant="outline" onClick={() => window.print()}>چاپ</Button>
        </>}
        tabs={<div className="flex flex-wrap items-center gap-2">
          <select aria-label="گزارش" className="text-sm" value={name} onChange={(e) => (window.location.href = `/analytics/reports/${e.target.value}`)}>
            {(cat.data?.groups ?? []).map((g: any) => <optgroup key={g.group} label={g.group}>{g.reports.map((x: any) => <option key={x.key} value={x.key}>{x.title}</option>)}</optgroup>)}</select>
          {meta?.axes?.length > 1 && <select aria-label="محور" className="text-sm" value={axis} onChange={(e) => setAxis(e.target.value)}>{meta.axes.map((a: string) => <option key={a} value={a}>{AXIS[a]}</option>)}</select>}
          <Link className="rounded-md px-3 py-2 text-sm text-hint hover:bg-ov hover:text-text" href="/analytics">بازگشت به نشانگر</Link>
        </div>} />
      <Filters value={p} onChange={setP} />
      {(favs.data ?? []).length > 0 && <div className="flex flex-wrap gap-2 text-xs print:hidden">{favs.data!.map((f) => <Link key={f.id} className="rounded-full border px-2 py-0.5" href={`/analytics/reports/${f.report}`} onClick={() => { setP(f.filters); }}>{f.name}</Link>)}</div>}
      {r?.amount_hidden && <p className="text-xs text-warning">مبلغ معاملات سایر همکاران برای شما نمایش داده نمی‌شود.</p>}
      {r && <Card><Chart type={r.chart} labels={r.labels} series={r.series} onPick={pick} /></Card>}
      {drill && <Card className="space-y-1 text-sm"><div className="flex justify-between"><b>{drill.title} ({faDigits(drill.items.length)})</b><button onClick={() => setDrill(null)}>×</button></div>
        <ul className="divide-y">{drill.items.map((i) => <li key={i.id} className="py-1"><Link className="text-brand" href={i.entity === "case" ? `/cases/${i.id}` : i.entity === "activity" ? "/activities" : `/deals/${i.id}`}>{i.number ? `#${faDigits(i.number)} ` : ""}{i.title}</Link>{i.amount != null && <span className="ms-2 text-hint">{faDigits(i.amount)}</span>}</li>)}</ul></Card>}
      {r && <div className="overflow-x-auto rounded-xl border"><table className="w-full text-sm"><thead className="bg-card text-right text-xs text-hint"><tr>{r.table.columns.map((c: string) => <th key={c} className="p-2">{c}</th>)}</tr></thead>
        <tbody>{r.table.rows.map((row: any[], i: number) => <tr key={i} className="border-t">{row.map((c, j) => <td key={j} className="p-2">{typeof c === "number" ? faDigits(c) : c ?? "—"}</td>)}</tr>)}</tbody></table></div>}
    </div>
  );
}
