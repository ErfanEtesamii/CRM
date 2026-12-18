"use client";
// Report viewer: summary tiles + chart + table, drill-down on click, axis switch, favourites, XLSX export, print.
import { Suspense, use, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, Download, Printer, Star, X } from "lucide-react";
import { api, download } from "@/lib/api";
import { faDigits, money } from "@/lib/fa";
import { PageHeader } from "@/components/ui/page-header";
import { Button, Card, CardSkeleton, Empty, ErrorState, Input, Modal, Num, Select, Tabs, useFlash } from "@/components/ui";
import ReportNav from "@/components/analytics/report-nav";
import Chart, { STATUS_COLOR } from "@/components/analytics/chart";
import Filters, { qs, type Params } from "@/components/analytics/filters";

const AXIS: Record<string, string> = { time: "زمان", users: "کاربران", product: "محصول", product_time: "محصول در زمان" };
const CASE_REPORTS = ["cases", "cases_overview", "case_speed", "team"];
const AMOUNT_REPORTS = ["incoming", "by_stage", "incoming_sources", "incoming_loss", "sales", "sales_loss", "sales_sources", "lost", "channels"];
const TIMELESS = ["by_stage", "incoming_sources", "incoming_loss", "sales_loss", "sales_sources", "case_speed", "team", "cases_overview", "funnel", "channels", "rfm", "on_time"];
const fmt = (v: any, unit: string) => (typeof v === "number" ? (unit === "amount" ? money(v) : faDigits(Math.round(v * 100) / 100)) : v ?? "—");

export default function ReportPage({ params }: { params: Promise<{ name: string }> }) {
  const { name } = use(params);
  return <Suspense fallback={<CardSkeleton n={3} />}><ReportView name={name} /></Suspense>;
}

function ReportView({ name }: { name: string }) {
  const router = useRouter();
  const qc = useQueryClient();
  const flash = useFlash();
  const sp = useSearchParams();
  const [p, setP] = useState<Params>(() => {
    const init: Params = { period: "this_month", granularity: "month" };
    sp.forEach((v, k) => { if (k !== "axis") init[k] = v; });
    return init;
  });
  const [axis, setAxis] = useState(sp.get("axis") ?? "time");
  useEffect(() => { setDrill(null); }, [name]);
  const [drill, setDrill] = useState<{ title: string; items: any[] } | null>(null);
  const [favOpen, setFavOpen] = useState(false);
  const [favName, setFavName] = useState("");
  const cat = useQuery<any>({ queryKey: ["an-cat"], queryFn: () => api("/analytics/catalog") });
  const favs = useQuery<any[]>({ queryKey: ["an-favs"], queryFn: () => api("/analytics/favorites") });
  const ready = p.period !== "custom" || !!(p.start && p.end);
  const q = useQuery<any>({ queryKey: ["an-report", name, p, axis], queryFn: () => api(`/analytics/reports/${name}?${qs(p, { axis })}`), enabled: ready });
  const r = q.data;
  const unit = r?.unit ?? p.unit ?? "count";
  const meta = (cat.data?.groups ?? []).flatMap((g: any) => g.reports).find((x: any) => x.key === name);
  const bucketKey = (i: number) => r?.keys?.[i] ?? String(i);
  const colorOf = (key: string, k: number) => STATUS_COLOR[key] ?? `var(--${["accent", "accent-2", "brand", "purple", "blue", "green-deco", "orange", "red-solid"][k % 8]})`;

  async function pick(i: number, series: string) {
    const res = await api<any>(`/analytics/reports/${name}/drill?${qs(p, { axis, bucket: bucketKey(i), series })}`);
    setDrill({ title: `${r.labels[i]} — ${r.series.find((s: any) => s.key === series)?.label ?? ""}`, items: res.items });
    setTimeout(() => document.getElementById("drill")?.scrollIntoView({ behavior: "smooth", block: "nearest" }), 50);
  }
  async function saveFav() {
    const n = favName.trim(); if (!n) return;
    await api("/analytics/favorites", { method: "POST", json: { name: n, report: name, filters: { ...p, axis } } });
    qc.invalidateQueries({ queryKey: ["an-favs"] }); setFavOpen(false); setFavName(""); flash("گزارش در علاقه‌مندی‌ها ذخیره شد");
  }
  function openFav(f: any) {
    if (f.report === name) { const { axis: a, ...rest } = f.filters ?? {}; setP(rest); if (a) setAxis(a); } else router.push(`/analytics/reports/${f.report}`);
  }

  // per-series totals for the summary tiles (rows with a per-series split only)
  const sums: { key: string; label: string; total: number }[] = (r?.series ?? []).map((s: any) => ({ key: s.key, label: s.label, total: s.values.reduce((a: number, b: number) => a + (Number(b) || 0), 0) }));
  const additive = r?.additive !== false;
  const grand = sums.reduce((a, s) => a + s.total, 0);
  const countCols: number[] = r?.table?.count_cols ?? [];
  const pctCols: number[] = r?.table?.pct_cols ?? [];
  const cell = (c: any, j: number) => typeof c !== "number" ? c ?? "—" : pctCols.includes(j) ? <Num>{faDigits(c)}٪</Num> : countCols.includes(j) ? <Num>{faDigits(c)}</Num> : <Num>{fmt(c, unit)}</Num>;
  const cols: string[] = r?.table?.columns ?? [];
  const rows: any[][] = r?.table?.rows ?? [];
  const numericTotals = cols.map((_, j) => (j === 0 || rows.some((row) => typeof row[j] !== "number") ? null : rows.reduce((a, row) => a + row[j], 0)));
  const showTotalRow = rows.length > 1 && r?.series?.length && numericTotals.some((t, j) => j > 0 && t != null) && ["incoming", "sales", "lost"].includes(name);

  const kind = CASE_REPORTS.includes(name) ? "case" : "deal";
  const query = qs(p);
  const axes: string[] = meta?.axes ?? [];
  return (
    <div className="grid items-start gap-4 lg:grid-cols-[240px_minmax(0,1fr)]">
      <aside className="hidden lg:sticky lg:top-20 lg:block">{cat.data && <ReportNav groups={cat.data.groups} active={name} query={query} />}</aside>
    <div className="min-w-0 space-y-4">
      <PageHeader className="print:hidden" title={r?.title ?? meta?.title ?? "گزارش"} description="روی ستون نمودار بزنید تا فهرست همان ستون باز شود."
        actions={<>
          <Button variant="ghost" onClick={() => setFavOpen(true)}><Star size={16} aria-hidden /> ذخیره در علاقه‌مندی‌ها</Button>
          <Button variant="outline" onClick={() => download(`/analytics/reports/${name}/export?${qs(p, { axis })}`, `report-${name}.xlsx`)}><Download size={16} aria-hidden /> خروجی اکسل</Button>
          <Button variant="outline" onClick={() => window.print()}><Printer size={16} aria-hidden /> چاپ</Button>
        </>}
        tabs={<div className="flex flex-wrap items-center gap-2">
          <Link className="inline-flex min-h-9 items-center gap-1 rounded-md px-3 text-sm text-hint hover:bg-ov hover:text-text" href="/analytics"><ArrowRight size={16} aria-hidden /> نشانگر</Link>
          <Select aria-label="گزارش" className="lg:hidden" value={name} onChange={(e) => router.push(`/analytics/reports/${e.target.value}?${query}`)}>
            {(cat.data?.groups ?? []).map((g: any) => <optgroup key={g.group} label={g.group}>{g.reports.map((x: any) => <option key={x.key} value={x.key}>{x.title}</option>)}</optgroup>)}</Select>
          {axes.length > 1 && <Tabs value={axes.includes(axis) ? axis : axes[0]} onChange={setAxis} items={axes.map((a) => ({ key: a, label: `بر محور ${AXIS[a]}` }))} />}
        </div>} />
      <Filters value={p} onChange={setP} kind={kind} show={{ unit: AMOUNT_REPORTS.includes(name), granularity: !TIMELESS.includes(name) }} />
      {(favs.data ?? []).length > 0 && <div className="flex flex-wrap items-center gap-2 text-xs print:hidden"><span className="text-hint">علاقه‌مندی‌ها:</span>
        {favs.data!.map((f) => <button key={f.id} onClick={() => openFav(f)} className="rounded-full border border-line bg-card px-3 py-1 hover:bg-ov">{f.name}</button>)}</div>}
      {r?.amount_hidden && <p className="rounded-md bg-warning-soft px-3 py-2 text-xs text-warning">مبلغ معاملات سایر همکاران برای شما نمایش داده نمی‌شود.</p>}

      {!ready && <Empty title="بازه‌ی دلخواه را کامل کنید" hint="تاریخ شروع و پایان را انتخاب کنید تا گزارش ساخته شود." />}
      {q.isLoading && ready && <CardSkeleton n={3} />}
      {q.isError && <Card><ErrorState onRetry={() => q.refetch()} /></Card>}

      {r && <>
        {sums.length > 0 && <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          {sums.length > 1 && additive && <div className="rounded-xl border border-line bg-card p-4 shadow-sm"><div className="text-xs text-hint">جمع کل</div><div className="mt-1 text-2xl font-extrabold"><Num>{fmt(grand, unit)}</Num></div></div>}
          {sums.map((s, k) => (
            <div key={s.key} className="rounded-xl border border-line bg-card p-4 shadow-sm">
              <div className="flex items-center gap-2 text-xs text-hint"><span className="h-2.5 w-2.5 rounded-full" style={{ background: colorOf(s.key, k) }} aria-hidden />{s.label}</div>
              <div className="mt-1 text-2xl font-extrabold"><Num>{fmt(s.total, unit)}</Num></div>
              {sums.length > 1 && additive && grand > 0 && <div className="text-xs text-hint">{faDigits(Math.round((s.total / grand) * 100))}٪ از کل</div>}
            </div>))}
        </div>}
        <Card title={<span>نمودار <span className="text-xs font-normal text-hint">({unit === "amount" ? "بر اساس مبلغ" : "بر اساس تعداد"}، محور: {AXIS[axis] ?? axis})</span></span>}>
          <Chart type={r.chart} labels={r.labels} series={r.series} onPick={pick} />
        </Card>
        {drill && <div id="drill"><Card title={<span>{drill.title} <span className="text-hint">({faDigits(drill.items.length)} مورد)</span></span>} action={<button aria-label="بستن فهرست" onClick={() => setDrill(null)} className="rounded-md p-1.5 text-hint hover:bg-ov"><X size={16} /></button>}>
          {drill.items.length === 0 ? <p className="text-sm text-hint">موردی نیست.</p> :
            <ul className="divide-y divide-line text-sm">{drill.items.map((i) => <li key={i.id} className="flex items-center justify-between gap-3 py-2">
              <Link className="text-brand hover:underline" href={i.entity === "case" ? `/cases/${i.id}` : i.entity === "activity" ? "/activities" : `/deals/${i.id}`}>{i.number ? `#${faDigits(i.number)} ` : ""}{i.title}</Link>
              {i.amount != null && <span className="text-hint"><Num>{money(i.amount)}</Num></span>}</li>)}</ul>}</Card></div>}
        {rows.length > 0 ? <div className="overflow-x-auto rounded-xl border border-line bg-card shadow-sm">
          <table className="w-full text-sm"><thead className="bg-card2 text-right text-xs text-hint"><tr>{cols.map((c) => <th key={c} className="whitespace-nowrap p-3 font-bold">{c}</th>)}</tr></thead>
            <tbody>{rows.map((row, i) => <tr key={i} className="border-t border-line hover:bg-ov">{row.map((c, j) => <td key={j} className={j === 0 ? "p-3 font-medium" : "p-3"}>{cell(c, j)}</td>)}</tr>)}</tbody>
            {showTotalRow && <tfoot><tr className="border-t-2 border-line bg-card2 font-bold"><td className="p-3">جمع</td>{numericTotals.slice(1).map((t, j) => <td key={j} className="p-3">{t == null ? "" : <Num>{fmt(t, unit)}</Num>}</td>)}</tr></tfoot>}
          </table></div> : <Empty title="در این بازه داده‌ای نیست" hint="بازه‌ی زمانی را بزرگ‌تر کنید یا فیلتر کاریز و کاربر را بردارید." />}
      </>}

    </div>
      <Modal open={favOpen} onClose={() => setFavOpen(false)} title="ذخیره در علاقه‌مندی‌ها" size="sm">
        <p className="mb-3 text-sm text-hint">فیلترها و محور فعلی با این نام ذخیره می‌شوند تا با یک کلیک دوباره باز شوند.</p>
        <Input autoFocus placeholder="مثلاً: معاملات ورودی ماه جاری" value={favName} onChange={(e) => setFavName(e.target.value)} onKeyDown={(e) => e.key === "Enter" && saveFav()} />
        <div className="mt-4 flex justify-end gap-2"><Button variant="ghost" onClick={() => setFavOpen(false)}>انصراف</Button><Button disabled={!favName.trim()} onClick={saveFav}>ذخیره</Button></div>
      </Modal>
    </div>
  );
}
