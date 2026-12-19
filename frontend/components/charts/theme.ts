// Shared ECharts RTL theme (review 1, part B item 6): Vazirmatn font, Persian-digit formatter, y-axis on the
// right, RTL legend, no internal scrollbars. Colours come from the design tokens so charts follow the theme.
import { faDigits } from "@/lib/fa";

export const CHART_COLORS = ["var(--accent)", "var(--accent-2)", "var(--brand)", "var(--purple)", "var(--blue)", "var(--green-deco)", "var(--orange)", "var(--red-solid)"];

function cssVar(name: string): string {
  if (typeof window === "undefined") return "#888";
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim() || "#888";
}

export function resolveColors(vars: string[]): string[] {
  return vars.map((v) => (v.startsWith("var(") ? cssVar(v.slice(4, -1)) : v));
}

/** Base option shared by every chart: RTL-aware legend/tooltip placement, token colours, Persian digits. */
export function baseOption(overrides: Record<string, any> = {}) {
  const hint = cssVar("--hint");
  // `legend` (boolean) and `tooltipTrigger` are switches for this helper, not ECharts options; spreading
  // `legend: true` into the option crashed ECharts ("Cannot use 'in' operator ... in true").
  const { legend: _legend, tooltipTrigger: _trigger, ...rest } = overrides;
  return {
    textStyle: { fontFamily: "Vazirmatn, sans-serif", color: cssVar("--text") },
    color: resolveColors(CHART_COLORS),
    grid: { containLabel: true, right: 48, left: 12, top: overrides.legend === false ? 24 : 48, bottom: 28 },
    legend: overrides.legend === false ? undefined : { top: 0, textStyle: { color: hint, fontFamily: "Vazirmatn, sans-serif" }, itemGap: 16 },
    tooltip: { trigger: overrides.tooltipTrigger ?? "axis", textStyle: { fontFamily: "Vazirmatn, sans-serif" }, valueFormatter: (v: any) => faDigits(typeof v === "number" ? Math.round(v).toLocaleString("en-US") : v) },
    ...rest,
  };
}

/** A category x-axis + value y-axis on the RIGHT (SPEC: Didar/RTL convention), Persian-digit labels. */
export function axes({ categories, yName }: { categories: string[]; yName?: string }) {
  const hint = cssVar("--hint");
  const line = cssVar("--line");
  return {
    xAxis: { type: "category", data: categories, axisLine: { lineStyle: { color: line } }, axisLabel: { color: hint, fontFamily: "Vazirmatn, sans-serif" } },
    yAxis: { type: "value", position: "right", name: yName, nameTextStyle: { color: hint }, splitLine: { lineStyle: { color: line, type: "dashed" } },
      axisLabel: { color: hint, formatter: (v: number) => faDigits(Math.round(v).toLocaleString("en-US")) } },
  };
}
