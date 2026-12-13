"use client";
// Report / dashboard chart, rebuilt on ECharts with the shared RTL theme (review 1 part B, item 6):
// grouped/stacked bars or a line, y-axis on the right, Persian digits. Clicking a bar/point calls onPick(i, key).
// Series that carry a deal status (won / open / lost) get a fixed, meaningful colour so the same status
// looks the same on every report; any other series falls back to the shared palette.
import ReactECharts from "echarts-for-react";
import { baseOption, axes, resolveColors, CHART_COLORS } from "@/components/charts/theme";
import { faDigits } from "@/lib/fa";

type Series = { key: string; label: string; values: number[] };

export const STATUS_COLOR: Record<string, string> = { won: "var(--green-deco)", open: "var(--blue)", lost: "var(--red-solid)", closed: "var(--green-deco)" };

export default function Chart({ type, labels, series, onPick, height = 300 }: { type: string; labels: string[]; series: Series[]; onPick?: (i: number, key: string) => void; height?: number }) {
  if (!labels.length || !series.length) return <p className="py-10 text-center text-sm text-hint">داده‌ای برای نمایش نیست.</p>;
  const stack = type === "stack", line = type === "line";
  const palette = resolveColors(CHART_COLORS);
  const colorOf = (s: Series, k: number) => resolveColors([STATUS_COLOR[s.key] ?? ""].filter(Boolean))[0] ?? palette[k % palette.length];
  const showLabels = labels.length <= 14;
  const option = {
    ...baseOption(),
    ...axes({ categories: labels }),
    series: series.map((s, k) => ({
      name: s.label, data: s.values, type: line ? "line" : "bar",
      stack: stack ? "total" : undefined, smooth: line, symbolSize: 7,
      barMinWidth: 24, barMaxWidth: 56, emphasis: { focus: "series" },
      itemStyle: { borderRadius: stack ? 0 : [4, 4, 0, 0], color: colorOf(s, k) },
      lineStyle: { color: colorOf(s, k), width: 2.5 },
      label: !line && showLabels ? { show: true, position: stack ? "inside" : "top", color: stack ? "#fff" : "var(--hint)", fontFamily: "Vazirmatn, sans-serif", fontSize: 12,
        formatter: (p: any) => (p.value ? faDigits(Math.round(p.value).toLocaleString("en-US")) : "") } : undefined,
    })),
  };
  return (
    <div className="cursor-pointer" title={onPick ? "برای دیدن فهرست معاملات روی ستون بزنید" : undefined}>
      <ReactECharts option={option} style={{ height, width: "100%" }} notMerge
        onEvents={onPick ? { click: (p: any) => onPick(p.dataIndex, series[p.seriesIndex]?.key) } : undefined} />
    </div>
  );
}
