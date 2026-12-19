"use client";
// "At a glance" hero: identity + actions + up to three tile groups in ONE card, so a manager reads the state of a
// page without scrolling. Tiles are numbers with a 1-2 word label; a tile with href/onClick drills down.
// Token colours only (tailwind semantic classes); dynamic column counts go through a CSS custom property.
import Link from "next/link";
import type { CSSProperties, ReactNode } from "react";
import type { LucideIcon } from "lucide-react";
import { cn } from "./cn";

export type GlanceTone = "brand" | "success" | "warning" | "danger" | "info" | "neutral";
export type GlanceTile = {
  label: string; value: ReactNode; tone?: GlanceTone; icon?: LucideIcon; hint?: string;
  zero?: boolean; href?: string; onClick?: () => void; selected?: boolean; testId?: string;
};
export type GlanceGroup = { caption?: string; tiles: GlanceTile[] };

const TONE: Record<GlanceTone, { bg: string; bar: string; chip: string; num: string }> = {
  brand: { bg: "bg-brand-soft", bar: "bg-brand", chip: "bg-brand-soft text-brand", num: "text-text" },
  success: { bg: "bg-success-soft", bar: "bg-success", chip: "bg-success-soft text-success", num: "text-success" },
  warning: { bg: "bg-warning-soft", bar: "bg-warning", chip: "bg-warning-soft text-warning", num: "text-warning" },
  danger: { bg: "bg-danger-soft", bar: "bg-danger", chip: "bg-danger-soft text-danger", num: "text-danger" },
  info: { bg: "bg-info-soft", bar: "bg-info", chip: "bg-info-soft text-info", num: "text-info" },
  neutral: { bg: "bg-ov", bar: "bg-line", chip: "bg-ov text-hint", num: "text-hint" },
};

function Tile({ t }: { t: GlanceTile }) {
  const tone = TONE[t.zero ? "neutral" : (t.tone ?? "brand")];
  const Icon = t.icon;
  const interactive = !!(t.href || t.onClick);
  const cls = cn(
    "group relative flex min-w-0 flex-col justify-center overflow-hidden rounded-xl border px-2 py-2 text-start transition duration-150 sm:px-3.5 sm:py-2.5",
    tone.bg, Icon && "sm:ps-12",
    t.selected ? "border-accent ring-2 ring-accent" : "border-transparent",
    interactive && "hover:-translate-y-0.5 hover:border-accent hover:shadow-lift focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent",
  );
  const body = (
    <>
      {Icon && <span aria-hidden className={cn("absolute start-2 top-1/2 hidden h-8 w-8 -translate-y-1/2 items-center justify-center rounded-lg bg-card shadow-sm sm:flex", tone.chip.split(" ").filter((c) => c.startsWith("text-")).join(" "))}><Icon size={16} /></span>}
      <span aria-hidden className={cn("absolute inset-x-3 bottom-0 h-0.5 rounded-full opacity-70", tone.bar)} />
      <span className="truncate text-[10.5px] font-bold text-hint sm:text-[12.5px]">{t.label}</span>
      <span className={cn("num font-extrabold leading-tight", typeof t.value === "string" && t.value.length > 6 ? "text-[14px] sm:whitespace-nowrap sm:text-[21px]" : "whitespace-nowrap text-[19px] sm:text-[24px]", tone.num)}>{t.value}</span>
      {t.hint && <span className="truncate text-[10px] text-hint sm:text-[11px]">{t.hint}</span>}
    </>
  );
  if (t.href) return <Link href={t.href} className={cls} data-testid={t.testId}>{body}</Link>;
  if (t.onClick) return <button type="button" onClick={t.onClick} aria-pressed={t.selected} className={cls} data-testid={t.testId}>{body}</button>;
  return <div className={cls} data-testid={t.testId}>{body}</div>;
}

// mobile (icons hidden, so tiles are narrow): 2 columns for 1-2 tiles, 4 for 4, otherwise 3 (no orphan holes);
// desktop: one column per tile, up to 5
const mobileCols = (n: number) => (n <= 2 ? "grid-cols-2" : n === 4 ? "grid-cols-4" : "grid-cols-3");

export function Glance({ title, description, icon: HeroIcon, tags, actions, range, groups, className }: {
  title: ReactNode; description?: ReactNode; icon?: LucideIcon; tags?: ReactNode; actions?: ReactNode; range?: ReactNode;
  groups: GlanceGroup[]; className?: string;
}) {
  const live = groups.filter((g) => g.tiles.length);
  return (
    <section className={cn("relative overflow-hidden rounded-2xl border border-line bg-gradient-to-bl from-brand-soft via-card to-card p-3 shadow-sm sm:p-4", className)}>
      <span aria-hidden className="absolute inset-x-0 top-0 h-1.5 bg-gradient-to-l from-accent via-brand to-teal" />
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2 pt-1">
        {HeroIcon && <span aria-hidden className="flex h-11 w-11 shrink-0 items-center justify-center rounded-2xl bg-brand text-brand-on shadow-lift sm:h-12 sm:w-12"><HeroIcon size={20} /></span>}
        <div className="min-w-[10rem] flex-1">
          <h1 className="text-lg font-bold leading-tight sm:text-2xl">{title}</h1>
          {description && <p className="mt-0.5 max-w-[70ch] truncate text-xs text-hint sm:text-sm">{description}</p>}
        </div>
        {tags && <div className="flex flex-wrap items-center gap-1.5">{tags}</div>}
        {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
      </div>
      {range && <div className="mt-2.5 flex flex-wrap items-center gap-2">{range}</div>}
      {live.length > 0 && (
        <div className="mt-3 grid gap-3 lg:flex">
          {live.map((g, gi) => (
            <div key={gi} className="min-w-0 lg:flex-[var(--n)]" style={{ "--n": g.tiles.length } as CSSProperties}>
              {g.caption && (
                <div className="mb-1.5 flex items-center gap-2 text-[11px] font-bold text-hint sm:text-xs">
                  <span className="h-3.5 w-1 rounded-full bg-accent" aria-hidden /><span className="rounded-full bg-card px-2 py-0.5 shadow-sm">{g.caption}</span>
                </div>
              )}
              <div className={cn("grid gap-2 sm:gap-2.5", mobileCols(g.tiles.length), "sm:grid-cols-[repeat(var(--n),minmax(0,1fr))]")} style={{ "--n": Math.min(g.tiles.length, 5) } as CSSProperties}>
                {g.tiles.map((t, i) => <Tile key={`${t.label}${i}`} t={t} />)}
              </div>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
