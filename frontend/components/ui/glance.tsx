"use client";
// Page head plus its numbers: one quiet line of "label value" pairs. Colour only marks something that needs
// attention (or is done); a number with href/onClick drills down.
import Link from "next/link";
import type { ReactNode } from "react";
import type { LucideIcon } from "lucide-react";
import { cn } from "./cn";
import { PageHead } from "./page-head";

export type GlanceTone = "brand" | "success" | "warning" | "danger" | "info" | "neutral";
export type GlanceTile = {
  label: string; value: ReactNode; tone?: GlanceTone; icon?: LucideIcon; hint?: string;
  zero?: boolean; href?: string; onClick?: () => void; selected?: boolean; testId?: string;
};
export type GlanceGroup = { caption?: string; tiles: GlanceTile[] };

const TONE: Partial<Record<GlanceTone, string>> = { success: "text-success", warning: "text-warning", danger: "text-danger" };

function Tile({ t }: { t: GlanceTile }) {
  const interactive = !!(t.href || t.onClick);
  const cls = cn("inline-flex min-h-9 items-baseline gap-2 rounded-lg border px-3 py-1 text-start",
    t.selected ? "border-accent bg-brand-soft" : "border-line bg-card", interactive && "transition hover:border-accent");
  const body = (
    <>
      <span className="text-xs text-hint">{t.label}</span>
      <span className={cn("num whitespace-nowrap text-base font-bold", t.zero ? "text-hint" : TONE[t.tone ?? "brand"])}>{t.value}</span>
    </>
  );
  const shared = { className: cls, "data-testid": t.testId, title: t.hint };
  if (t.href) return <Link href={t.href} {...shared}>{body}</Link>;
  if (t.onClick) return <button type="button" onClick={t.onClick} aria-pressed={t.selected} {...shared}>{body}</button>;
  return <div {...shared}>{body}</div>;
}

export function Glance({ title, description, tags, actions, range, groups, className }: {
  title: ReactNode; description?: ReactNode; icon?: LucideIcon; tags?: ReactNode; actions?: ReactNode; range?: ReactNode;
  groups: GlanceGroup[]; className?: string;
}) {
  const tiles = groups.flatMap((g) => g.tiles);
  return (
    <section className={className}>
      <PageHead title={title} description={description} tags={tags} actions={actions} className="!mb-2" />
      {range && <div className="mb-2 flex flex-wrap items-center gap-2">{range}</div>}
      {tiles.length > 0 && <div className="flex flex-wrap gap-2">{tiles.map((t, i) => <Tile key={`${t.label}${i}`} t={t} />)}</div>}
    </section>
  );
}
