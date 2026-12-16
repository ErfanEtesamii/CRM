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

const TONE: Record<GlanceTone, { chip: string; num: string }> = {
  brand: { chip: "bg-brand-soft text-brand", num: "text-text" },
  success: { chip: "bg-success-soft text-success", num: "text-success" },
  warning: { chip: "bg-warning-soft text-warning", num: "text-warning" },
  danger: { chip: "bg-danger-soft text-danger", num: "text-danger" },
  info: { chip: "bg-info-soft text-info", num: "text-info" },
  neutral: { chip: "bg-ov text-hint", num: "text-hint" },
};

function Tile({ t }: { t: GlanceTile }) {
  const tone = TONE[t.zero ? "neutral" : (t.tone ?? "brand")];
  const Icon = t.icon;
  const interactive = !!(t.href || t.onClick);
  const cls = cn(
    "group relative flex min-w-0 flex-col justify-center overflow-hidden rounded-xl border bg-gradient-to-br from-ov to-card px-3 py-2 pe-3 text-start transition duration-150 sm:px-3.5 sm:py-2.5",
    Icon && "ps-9 sm:ps-10",
    t.selected ? "border-accent ring-1 ring-accent" : "border-line",
    interactive && "hover:-translate-y-0.5 hover:border-accent hover:shadow-lift focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent",
  );
  const body = (
    <>
      {Icon && <span aria-hidden className={cn("absolute left-0 top-0 flex h-7 w-7 items-center justify-center rounded-br-xl sm:h-8 sm:w-8", tone.chip)}><Icon size={15} /></span>}
      <span className="truncate text-[10.5px] font-bold text-hint sm:text-[12.5px]">{t.label}</span>
      <span className={cn("num text-[19px] font-extrabold leading-tight sm:text-[24px]", tone.num)}>{t.value}</span>
      {t.hint && <span className="truncate text-[10px] text-hint sm:text-[11px]">{t.hint}</span>}
    </>
  );
  if (t.href) return <Link href={t.href} className={cls} data-testid={t.testId}>{body}</Link>;
  if (t.onClick) return <button type="button" onClick={t.onClick} aria-pressed={t.selected} className={cls} data-testid={t.testId}>{body}</button>;
  return <div className={cls} data-testid={t.testId}>{body}</div>;
}

// mobile: 2 columns for 1, 2 or 4 tiles, otherwise 3 (no orphan holes); desktop: one column per tile, up to 5
const mobileCols = (n: number) => (n <= 2 || n === 4 ? "grid-cols-2" : "grid-cols-3");

export function Glance({ title, description, icon: HeroIcon, tags, actions, range, groups, className }: {
  title: ReactNode; description?: ReactNode; icon?: LucideIcon; tags?: ReactNode; actions?: ReactNode; range?: ReactNode;
  groups: GlanceGroup[]; className?: string;
}) {
  const live = groups.filter((g) => g.tiles.length);
  return (
    <section className={cn("relative overflow-hidden rounded-2xl border border-line bg-card p-3 shadow-sm sm:p-4", className)}>
      <span aria-hidden className="absolute inset-x-0 top-0 h-1 bg-gradient-to-l from-accent via-brand to-teal" />
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2 pt-1">
        {HeroIcon && <span aria-hidden className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-brand-soft text-brand shadow-sm sm:h-12 sm:w-12"><HeroIcon size={20} /></span>}
        <div className="min-w-0 flex-1">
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
                  <span className="h-3.5 w-1 rounded-full bg-accent" aria-hidden />{g.caption}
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
