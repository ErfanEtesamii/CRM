"use client";
// Report chart. Stacked reports (several series) show soft gradient columns on one side and a "share" ring with a
// ranked legend on the other, so both the trend and the split are readable at a glance. Single-series reports show
// gradient columns; line reports show a smooth area. Clicking a column / point calls onPick(i, seriesKey).
import ReactECharts from "echarts-for-react";
import { faDigits } from "@/lib/fa";

type Series = { key: string; label: string; values: number[] };

// won = green, open = purple, lost = red (tokens only; everything else follows the shared palette)
export const STATUS_COLOR: Record<string, string> = { won: "var(--green-deco)", open: "var(--purple)", lost: "var(--red-solid)", closed: "var(--green-deco)" };
const PALETTE = ["var(--purple)", "var(--accent-2)", "var(--accent)", "var(--green-deco)", "var(--brand)", "var(--orange)", "var(--blue)", "var(--red-solid)"];

const cssVar = (n: string) => (typeof window === "undefined" ? "#888" : getComputedStyle(document.documentElement).getPropertyValue(n).trim() || "#888");
const resolve = (v: string) => (v.startsWith("var(") ? cssVar(v.slice(4, -1)) : v);
const alpha = (c: string, a: number) => (/^#[0-9a-f]{6}$/i.test(c) ? c + Math.round(a * 255).toString(16).padStart(2, "0") : c);
const num = (v: number) => faDigits(Math.round(v).toLocaleString("en-US"));
const FONT = "Vazirmatn, sans-serif";

export default function Chart({ type, labels, series, onPick, height = 300 }: { type: string; labels: string[]; series: Series[]; onPick?: (i: number, key: string) => void; height?: number }) {
  if (!labels.length || !series.length) return <p className="py-10 text-center text-sm text-hint">داده‌ای برای نمایش نیست.</p>;
  const stack = type === "stack", line = type === "line";
  const color = (s: Series, k: number) => resolve(STATUS_COLOR[s.key] ?? PALETTE[k % PALETTE.length]);
  const hint = cssVar("--hint"), lineC = cssVar("--line"), text = cssVar("--text"), card = cssVar("--card");
  const grad = (c: string, top = 1, bottom = 0.55) => ({ type: "linear", x: 0, y: 0, x2: 0, y2: 1, colorStops: [{ offset: 0, color: alpha(c, top) }, { offset: 1, color: alpha(c, bottom) }] });
  const many = labels.length > 14;

  const bars = {
    textStyle: { fontFamily: FONT, color: text },
    grid: { containLabel: true, right: 36, left: 8, top: 24, bottom: 8 },
    tooltip: { trigger: "axis", axisPointer: { type: "shadow", shadowStyle: { color: alpha(cssVar("--brand"), 0.06) } }, backgroundColor: card, borderColor: lineC, textStyle: { color: text, fontFamily: FONT },
      extraCssText: "border-radius:12px;box-shadow:0 10px 30px -10px rgba(0,0,0,.35);padding:10px 14px", valueFormatter: (v: any) => num(Number(v)) },
    xAxis: { type: "category", data: labels, axisTick: { show: false }, axisLine: { lineStyle: { color: lineC } }, axisLabel: { color: hint, fontFamily: FONT, margin: 12 } },
    yAxis: { type: "value", position: "right", splitNumber: 4, axisLine: { show: false }, axisTick: { show: false }, splitLine: { lineStyle: { color: lineC, type: [4, 6] } }, axisLabel: { color: hint, fontFamily: FONT, formatter: (v: number) => num(v) } },
    series: series.map((s, k) => {
      const c = color(s, k), last = k === series.length - 1;
      if (line) return { name: s.label, type: "line", data: s.values, smooth: 0.35, symbol: "circle", symbolSize: 9, showSymbol: !many, lineStyle: { width: 3, color: c }, itemStyle: { color: card, borderColor: c, borderWidth: 3 },
        areaStyle: { color: grad(c, 0.28, 0.02) }, emphasis: { focus: "series" } };
      return { name: s.label, type: "bar", data: s.values, stack: stack ? "total" : undefined, barMaxWidth: labels.length <= 3 ? 84 : 52, barGap: "12%",
        itemStyle: { color: grad(c), borderRadius: stack ? (last ? [10, 10, 0, 0] : 0) : [10, 10, 0, 0], borderColor: stack ? card : undefined, borderWidth: stack ? 1.5 : 0 },
        label: !many ? { show: true, position: stack ? "inside" : "top", fontFamily: FONT, fontSize: 12, fontWeight: 700, color: stack ? "#fff" : text, formatter: (p: any) => (p.value ? num(p.value) : "") } : undefined,
        emphasis: { focus: "series", itemStyle: { shadowBlur: 14, shadowColor: alpha(c, 0.5) } } };
    }),
  };

  const sums = series.map((s, k) => ({ key: s.key, label: s.label, total: s.values.reduce((a, b) => a + (Number(b) || 0), 0), color: color(s, k) }));
  const grand = sums.reduce((a, s) => a + s.total, 0);
  const showRing = stack && series.length > 1 && grand > 0;
  const ring = {
    textStyle: { fontFamily: FONT },
    tooltip: { trigger: "item", backgroundColor: card, borderColor: lineC, textStyle: { color: text, fontFamily: FONT }, formatter: (p: any) => `${p.name}: ${num(p.value)} (${faDigits(Math.round(p.percent))}٪)` },
    title: { text: num(grand), subtext: "جمع کل", left: "center", top: "center", itemGap: 2, textStyle: { fontFamily: FONT, fontSize: 26, fontWeight: 800, color: text }, subtextStyle: { fontFamily: FONT, fontSize: 12, color: hint } },
    series: [{ type: "pie", radius: ["62%", "86%"], avoidLabelOverlap: false, padAngle: 3, label: { show: false }, labelLine: { show: false },
      itemStyle: { borderRadius: 10, borderColor: card, borderWidth: 2 }, emphasis: { scaleSize: 6 },
      data: sums.filter((s) => s.total > 0).map((s) => ({ name: s.label, value: s.total, itemStyle: { color: s.color } })) }],
  };

  const onEvents = onPick ? { click: (p: any) => onPick(p.dataIndex, series[p.seriesIndex]?.key) } : undefined;
  return (
    <div className={showRing ? "grid items-center gap-6 lg:grid-cols-[minmax(0,1fr)_260px]" : ""}>
      <div className={onPick ? "cursor-pointer" : ""} title={onPick ? "برای دیدن فهرست معاملات روی ستون بزنید" : undefined}>
        <ReactECharts option={bars} style={{ height, width: "100%" }} notMerge onEvents={onEvents} />
      </div>
      {showRing && (
        <div className="space-y-4 border-t border-line pt-4 lg:border-s lg:border-t-0 lg:ps-6 lg:pt-0">
          <p className="text-xs font-bold text-hint">سهم هر وضعیت</p>
          <ReactECharts option={ring} style={{ height: 180, width: "100%" }} notMerge />
          <ul className="space-y-2.5 text-sm">
            {[...sums].sort((a, b) => b.total - a.total).map((s) => (
              <li key={s.key}>
                <div className="mb-1 flex items-center justify-between gap-2"><span className="flex items-center gap-2"><span className="h-2.5 w-2.5 rounded-full" style={{ background: s.color }} aria-hidden />{s.label}</span>
                  <span className="font-bold num">{num(s.total)} <span className="text-xs font-normal text-hint">({faDigits(Math.round((s.total / grand) * 100))}٪)</span></span></div>
                <div className="h-1.5 overflow-hidden rounded-full bg-ov8"><div className="h-full rounded-full" style={{ width: `${(s.total / grand) * 100}%`, background: s.color }} /></div>
              </li>))}
          </ul>
        </div>
      )}
    </div>
  );
}
