"use client";
// Kanban / forecast card (SPEC 4.2.2): tag bar, title + product count, owner + person/company, amount, health icon.
import Link from "next/link";
import { AlertTriangle, CircleAlert, Hourglass, Leaf } from "lucide-react";
import { faDigits, money } from "@/lib/fa";
import { KIND, type Card } from "@/lib/pipelines";
import { Avatar, cn } from "@/components/ui";
import CardPeek from "./card-peek";

export function HealthIcons({ h, kind }: { h: Card["health"]; kind?: string }) {
  return (
    <span className="flex items-center gap-1">
      {h.no_next && <AlertTriangle size={14} className="text-warning" aria-label="فعالیت بعدی ندارد"><title>فعالیت بعدی ندارد</title></AlertTriangle>}
      {h.overdue && <CircleAlert size={14} className="text-danger" aria-label="فعالیت عقب‌افتاده"><title>فعالیت عقب‌افتاده</title></CircleAlert>}
      {h.stagnant && <Hourglass size={14} className="text-info" aria-label="راکد"><title>راکد: بیش از حد در این مرحله مانده</title></Hourglass>}
      {h.rotten && <Leaf size={14} className="rotate-180 text-warning" aria-label="فاسد شده"><title>فاسد شده: مدت زیادی بدون فعالیت</title></Leaf>}
      {h.score !== null && h.score !== undefined && (
        <span className={cn("inline-block h-2.5 w-2.5 rounded-full", h.score >= 70 ? "bg-success-solid" : h.score >= 40 ? "bg-warning" : "bg-danger-solid")}
          title={`امتیاز سلامت ${faDigits(h.score)}`} aria-label={`امتیاز سلامت ${faDigits(h.score)}`} />
      )}
    </span>
  );
}

/** One status icon, chosen by priority (overdue > no next activity > rotten > stagnant); its colour IS the health signal. */
function CardHealthIcon({ h }: { h: Card["health"] }) {
  if (h.overdue) return <CircleAlert size={14} className="text-danger" aria-label="فعالیت عقب‌افتاده"><title>فعالیت عقب‌افتاده</title></CircleAlert>;
  if (h.no_next) return <AlertTriangle size={14} className="text-warning" aria-label="فعالیت بعدی ندارد"><title>فعالیت بعدی ندارد</title></AlertTriangle>;
  if (h.rotten) return <Leaf size={14} className="rotate-180 text-warning" aria-label="فاسد شده"><title>فاسد شده: مدت زیادی بدون فعالیت</title></Leaf>;
  if (h.stagnant) return <Hourglass size={14} className="text-info" aria-label="راکد"><title>راکد: بیش از حد در این مرحله مانده</title></Hourglass>;
  return null;
}

export default function ItemCard({ c, progress, overlay }: { c: Card; progress?: boolean; overlay?: boolean }) {
  if (c.masked) {
    return <div className="rounded-lg border border-dashed border-line bg-card p-2 text-sm text-hint">{c.title} <span className="text-xs">(پنهان)</span></div>;
  }
  const base = KIND[c.kind].base;
  const tags = c.tags.slice(0, 3);
  const contact = [c.person, c.company].filter(Boolean).join(" | ");
  return (
    <Link href={`${base}/${c.id}`} draggable={false} data-testid="item-card" data-id={c.id}
      className={cn("group relative block cursor-grab select-none overflow-hidden rounded-lg border border-line bg-card text-sm transition duration-150 hover:shadow-lift hover:text-text active:cursor-grabbing", overlay && "rotate-[1.5deg] cursor-grabbing shadow-pop")}>
      {!overlay && <CardPeek c={c} />}
      <div className="space-y-2.5 px-3.5 py-3">
        {tags.length > 0 && <div className="flex gap-1">{tags.map((t) => <span key={t.id} className="h-1 w-9 rounded-full" style={{ background: t.color }} title={t.name} aria-label={t.name} />)}</div>}
        <p className="line-clamp-2 font-bold leading-6">
          {c.title}
          {c.lines_count > 0 && <span className="ms-1.5 whitespace-nowrap text-xs font-normal text-hint">{faDigits(c.lines_count)} محصول</span>}
        </p>
        {(contact || c.owner) && (
          <div className="flex items-center gap-2 text-hint">
            {c.owner && <span className="flex shrink-0" title={c.owner}><Avatar name={c.owner} size={28} /></span>}
            <span className="min-w-0 truncate text-xs">{contact}</span>
          </div>
        )}
        {progress && c.stage_progress && (
          <div className="h-1 rounded bg-ov" title={`${c.stage} (${faDigits(c.stage_progress.index)} از ${faDigits(c.stage_progress.total)})`}>
            <div className="h-1 rounded bg-accent" style={{ width: `${(100 * c.stage_progress.index) / c.stage_progress.total}%` }} />
          </div>
        )}
        <div className="flex min-h-5 items-center justify-between gap-2">
          <span className="whitespace-nowrap text-hint num">{c.kind === "deal" && c.amount !== null ? money(c.amount) : ""}</span>
          <CardHealthIcon h={c.health} />
        </div>
      </div>
    </Link>
  );
}
