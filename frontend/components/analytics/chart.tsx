"use client";
// Dependency-free SVG chart: grouped/stacked bars, line, funnel. Clicking a bar calls onPick(label index, series key) for the drill-down.
import { faDigits } from "@/lib/fa";

// chart palette = the design tokens (amber leads, teal second), so it follows the light/dark theme
const COLORS = ["var(--accent)", "var(--accent-2)", "var(--brand)", "var(--purple)", "var(--blue)", "var(--green-deco)", "var(--orange)", "var(--red-solid)"];
type Series = { key: string; label: string; values: number[] };

export default function Chart({ type, labels, series, onPick }: { type: string; labels: string[]; series: Series[]; onPick?: (i: number, key: string) => void }) {
  if (!labels.length || !series.length) return <p className="py-8 text-center text-sm text-hint">داده‌ای برای نمایش نیست.</p>;
  const W = Math.max(480, labels.length * 56 + 60), H = 240, pad = { l: 44, r: 8, t: 10, b: 54 };
  const stack = type === "stack", line = type === "line";
  const totals = labels.map((_, i) => series.reduce((a, s) => a + (s.values[i] || 0), 0));
  const max = Math.max(1, ...(stack ? totals : series.flatMap((s) => s.values)));
  const iw = (W - pad.l - pad.r) / labels.length, ih = H - pad.t - pad.b;
  const y = (v: number) => pad.t + ih - (v / max) * ih;
  const bw = Math.min(stack ? iw * 0.6 : (iw * 0.8) / series.length, 44);
  return (
    <div className="overflow-x-auto">
      <svg viewBox={`0 0 ${W} ${H}`} width="100%" height={H} preserveAspectRatio="xMidYMid meet" role="img" aria-label="نمودار" style={{ minWidth: Math.min(W, 640), maxHeight: 320 }}>
        {[0, 0.5, 1].map((g) => <g key={g}><line x1={pad.l} x2={W - pad.r} y1={y(max * g)} y2={y(max * g)} stroke="var(--ov-12)" strokeDasharray="3 4" /><text x={pad.l - 4} y={y(max * g) + 4} fontSize="11" textAnchor="end" fill="var(--hint)">{faDigits(Math.round(max * g))}</text></g>)}
        {labels.map((l, i) => {
          const x0 = pad.l + i * iw;
          let acc = 0;
          return (
            <g key={i}>
              {!line && series.map((s, k) => {
                const v = s.values[i] || 0;
                const h = (v / max) * ih;
                const x = stack ? x0 + (iw - bw) / 2 : x0 + (iw - bw * series.length) / 2 + k * bw;
                const yy = stack ? y(acc + v) : y(v);
                acc += v;
                return <rect key={s.key} x={x} y={yy} width={bw} height={Math.max(h, 0)} fill={COLORS[k % COLORS.length]} rx="3" className={onPick ? "cursor-pointer" : ""} onClick={() => onPick?.(i, s.key)}><title>{`${s.label}: ${faDigits(v)}`}</title></rect>;
              })}
              <text x={x0 + iw / 2} y={H - pad.b + 14} fontSize="11" textAnchor="middle" fill="var(--hint)" transform={`rotate(25 ${x0 + iw / 2} ${H - pad.b + 14})`}>{l.length > 14 ? l.slice(0, 13) + "…" : l}</text>
            </g>
          );
        })}
        {line && series.map((s, k) => <g key={s.key}><polyline fill="none" stroke={COLORS[k % COLORS.length]} strokeWidth="2" points={s.values.map((v, i) => `${pad.l + i * iw + iw / 2},${y(v)}`).join(" ")} />
          {s.values.map((v, i) => <circle key={i} cx={pad.l + i * iw + iw / 2} cy={y(v)} r="4" fill={COLORS[k % COLORS.length]} className={onPick ? "cursor-pointer" : ""} onClick={() => onPick?.(i, s.key)}><title>{`${s.label}: ${faDigits(v)}`}</title></circle>)}</g>)}
      </svg>
      <div className="mt-1 flex flex-wrap gap-3 text-xs">{series.map((s, k) => <span key={s.key} className="flex items-center gap-1"><i className="inline-block h-2 w-3 rounded" style={{ background: COLORS[k % COLORS.length] }} />{s.label}</span>)}</div>
    </div>
  );
}
