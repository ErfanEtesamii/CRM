"use client";
// "At a glance" hero: identity + actions + up to three tile groups in ONE card, so a manager reads the state of a
// page without scrolling. Tiles are numbers with a 1-2 word label; a tile with href/onClick drills down.
// Token colours only (tailwind semantic classes); dynamic column counts go through a CSS custom property.
import Link from "next/link";
import type { ReactNode } from "react";
import type { LucideIcon } from "lucide-react";
import { cn } from "./cn";
import { PageHeader } from "./page-header";

export type GlanceTone = "brand" | "success" | "warning" | "danger" | "info" | "neutral";
export type GlanceTile = {
  label: string; value: ReactNode; tone?: GlanceTone; icon?: LucideIcon; hint?: string;
  zero?: boolean; href?: string; onClick?: () => void; selected?: boolean; testId?: string;
};
export type GlanceGroup = { caption?: string; tiles: GlanceTile[] };

/** Figures as plain words next to the title. A figure that is zero says nothing, so it is left out. */
export function StatLine({ tiles }: { tiles: GlanceTile[] }) {
  const live = tiles.filter((t) => !t.zero || t.selected);
  if (!live.length) return null;
  return (
    <div className="flex flex-wrap items-baseline gap-x-5 gap-y-1 text-sm text-hint">
      {live.map((t, i) => {
        const body = <>{t.label} <span className={cn("num font-bold", t.selected ? "text-brand" : t.tone === "danger" ? "text-danger" : "text-text")}>{t.value}</span>{t.hint && <span className="text-xs"> {t.hint}</span>}</>;
        const cls = cn("whitespace-nowrap", (t.href || t.onClick) && "transition hover:text-text", t.selected && "text-brand underline underline-offset-8");
        const k = `${t.label}${i}`;
        if (t.href) return <Link key={k} href={t.href} className={cls} data-testid={t.testId}>{body}</Link>;
        if (t.onClick) return <button key={k} type="button" onClick={t.onClick} aria-pressed={t.selected} className={cls} data-testid={t.testId}>{body}</button>;
        return <span key={k} className={cls} data-testid={t.testId}>{body}</span>;
      })}
    </div>
  );
}

/** For dashboards only, where the figures are the content: one strip. Ink stays neutral; only danger/warning figures that are not zero take a colour. */
export function StatStrip({ tiles: all }: { tiles: GlanceTile[] }) {
  const tiles = all.filter((t) => !t.zero || t.selected);
  if (!tiles.length) return null;
  return (
    <div className="flex overflow-x-auto rounded-xl border border-line bg-card">
      {tiles.map((t, i) => {
        const ink = t.zero ? "text-hint" : t.tone === "danger" ? "text-danger" : t.tone === "warning" ? "text-warning" : "text-text";
        const cls = cn("relative flex min-w-[7.5rem] flex-[1_0_auto] flex-col justify-start border-e border-line px-4 py-3 text-start last:border-e-0",
          (t.href || t.onClick) && "transition hover:bg-ov4", t.selected && "bg-brand-soft hover:bg-brand-soft");
        const body = <>
          <span className="block truncate text-xs text-hint">{t.label}</span>
          <span className={cn("num block whitespace-nowrap text-lg font-bold leading-8", ink)}>{t.value}</span>
          {t.hint && <span className="block truncate text-xs text-hint">{t.hint}</span>}
        </>;
        const k = `${t.label}${i}`;
        if (t.href) return <Link key={k} href={t.href} className={cls} data-testid={t.testId}>{body}</Link>;
        if (t.onClick) return <button key={k} type="button" onClick={t.onClick} aria-pressed={t.selected} className={cls} data-testid={t.testId}>{body}</button>;
        return <div key={k} className={cls} data-testid={t.testId}>{body}</div>;
      })}
    </div>
  );
}

export function Glance({ title, description, tags, actions, range, groups, strip, className }: {
  title: ReactNode; description?: string; /** dashboards: show the figures as a strip */ strip?: boolean; icon?: LucideIcon; tags?: ReactNode; actions?: ReactNode; range?: ReactNode;
  groups: GlanceGroup[]; className?: string;
}) {
  const tiles = groups.flatMap((g) => g.tiles);
  return (
    <div className={cn("space-y-4", className)}>
      <PageHeader className="mb-0" title={title} description={description} note={!strip && tiles.some((t) => !t.zero || t.selected) ? <StatLine tiles={tiles} /> : undefined} actions={(tags || actions) ? <>{tags}{actions}</> : undefined} />
      {range && <div className="flex flex-wrap items-center gap-2">{range}</div>}
      {strip && tiles.length > 0 && <StatStrip tiles={tiles} />}
    </div>
  );
}
