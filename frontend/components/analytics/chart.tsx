"use client";
// Report / dashboard chart, rebuilt on ECharts with the shared RTL theme (review 1 part B, item 6):
// grouped/stacked bars or a line, y-axis on the right, Persian digits. Clicking a bar/point calls onPick(i, key).
import ReactECharts from "echarts-for-react";
import { baseOption, axes, resolveColors, CHART_COLORS } from "@/components/charts/theme";

type Series = { key: string; label: string; values: number[] };

export default function Chart({ type, labels, series, onPick }: { type: string; labels: string[]; series: Series[]; onPick?: (i: number, key: string) => void }) {
  if (!labels.length || !series.length) return <p className="py-8 text-center text-sm text-hint">داده‌ای برای نمایش نیست.</p>;
  const stack = type === "stack", line = type === "line";
  const colors = resolveColors(CHART_COLORS);
  const option = {
    ...baseOption(),
    ...axes({ categories: labels }),
    series: series.map((s, k) => ({
      name: s.label, data: s.values, type: line ? "line" : "bar",
      stack: stack ? "total" : undefined, smooth: line, symbolSize: 7,
      barMinWidth: 24, barMaxWidth: 64, itemStyle: { borderRadius: stack ? 0 : [4, 4, 0, 0], color: colors[k % colors.length] },
      label: !line && !stack ? undefined : undefined,
    })),
  };
  return (
    <div>
      <ReactECharts option={option} style={{ height: 280, width: "100%" }} notMerge
        onEvents={onPick ? { click: (p: any) => onPick(p.dataIndex, series[p.seriesIndex]?.key) } : undefined} />
    </div>
  );
}
