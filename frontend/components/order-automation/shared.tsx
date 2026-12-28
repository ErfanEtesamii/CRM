"use client";
// Small pieces shared by the order-automation tabs: source colours, stat tiles, toggles and form fields.
import type { LucideIcon } from "lucide-react";
import { Input, Switch, cn } from "@/components/ui";

export const SOURCE_COLORS: Record<string, string> = {
  farazhonar: "var(--accent)", digikala: "var(--red-solid)", digikala2: "var(--orange)", digikala_warehouse: "var(--brand)",
  snappshop: "var(--green-deco)", snappshop2: "var(--accent-2)", basalam: "var(--purple)", tapsishop: "var(--blue)", manual: "var(--hint)",
};
export const colorOf = (source: string) => SOURCE_COLORS[source] ?? "var(--brand)";

export function SourceDot({ source }: { source: string }) {
  return <span aria-hidden className="inline-block h-2.5 w-2.5 shrink-0 rounded-full" style={{ background: colorOf(source) }} />;
}

const TILE = {
  brand: "bg-brand-soft text-brand", accent: "bg-warning-soft text-warning", success: "bg-success-soft text-success",
  danger: "bg-danger-soft text-danger", info: "bg-info-soft text-info",
};

export function Stat({ icon: I, label, value, hint, tone = "brand", onClick }: {
  icon: LucideIcon; label: string; value: string; hint?: React.ReactNode; tone?: keyof typeof TILE; onClick?: () => void;
}) {
  const Tag = onClick ? "button" : "div";
  return (
    <Tag onClick={onClick} className={cn("flex w-full items-start gap-3 rounded-2xl border border-line bg-card p-4 text-right shadow-sm",
      onClick && "transition duration-200 hover:-translate-y-0.5 hover:shadow-md")}>
      <span className={cn("flex h-11 w-11 shrink-0 items-center justify-center rounded-xl", TILE[tone])}><I size={22} aria-hidden /></span>
      <span className="min-w-0">
        <span className="block text-xs text-hint">{label}</span>
        <span className="mt-1 block truncate text-xl font-black">{value}</span>
        {hint && <span className="mt-0.5 block text-xs text-hint">{hint}</span>}
      </span>
    </Tag>
  );
}

export type Save = (patch: Record<string, unknown>) => Promise<boolean>;

export function Toggle({ label, hint, checked, onChange }: { label: string; hint?: string; checked: boolean; onChange: (v: boolean) => void }) {
  return (
    <div className="flex items-start gap-3 rounded-xl bg-ov px-3 py-2">
      <Switch label={label} checked={checked} onChange={onChange} />
      <span className="text-sm"><b className="block font-medium">{label}</b>{hint && <span className="text-xs text-hint">{hint}</span>}</span>
    </div>
  );
}

export function Text({ label, value, onChange, rtl, ...p }: { label: string; value: string | number; onChange: (v: string) => void; placeholder?: string; type?: string; rtl?: boolean }) {
  return <label className="block text-sm"><span className="mb-1 block font-medium text-hint">{label}</span><Input className="w-full" dir={rtl ? "rtl" : "ltr"} autoComplete="off" value={value} onChange={(e) => onChange(e.target.value)} {...p} /></label>;
}
