"use client";
// Kanban / forecast card (SPEC 4.2.2): tag bar, title, products, person/company, amount, age, owner, health icons.
import Link from "next/link";
import { AlertTriangle, CircleAlert, Hourglass, Leaf, Package } from "lucide-react";
import { faDigits, money } from "@/lib/fa";
import { KIND, type Card } from "@/lib/pipelines";
import { Avatar, cn } from "@/components/ui";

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

function healthBar(h: any) {
  if (!h || h.score === null || h.score === undefined) return "bg-transparent";
  return h.score >= 70 ? "bg-success-solid" : h.score >= 40 ? "bg-warning" : "bg-danger-solid";
}

export default function ItemCard({ c, draggable, onDragStart, progress }: {
  c: Card; draggable?: boolean; onDragStart?: (e: React.DragEvent) => void; progress?: boolean;
}) {
  if (c.masked) {
    return <div className="rounded-lg border border-dashed border-line bg-card p-2 text-sm text-hint">{c.title} <span className="text-xs">(پنهان)</span></div>;
  }
  const base = KIND[c.kind].base;
  return (
    <div draggable={draggable} onDragStart={onDragStart} data-testid="item-card" data-id={c.id}
      className={cn("group relative cursor-grab overflow-hidden rounded-lg border border-line bg-card text-sm shadow-sm transition duration-150 hover:-translate-y-0.5 hover:shadow-lift active:cursor-grabbing active:rotate-[1.5deg] active:shadow-pop", "ps-1")}>
      <span className={cn("absolute inset-y-0 start-0 w-1", healthBar(c.health))} aria-hidden />
      {c.tags.length > 0 && <div className="flex h-1.5">{c.tags.map((t) => <span key={t.id} className="flex-1" style={{ background: t.color }} title={t.name} />)}</div>}
      <div className="space-y-1 p-2">
        <Link href={`${base}/${c.id}`} className="block font-medium hover:text-brand">{c.title}</Link>
        {(c.person || c.company) && <p className="truncate text-xs text-hint">{[c.person, c.company].filter(Boolean).join(" · ")}</p>}
        <div className="flex items-center justify-between text-xs text-hint">
          <span className="flex items-center gap-2">
            {c.kind === "deal" && c.amount !== null && <span className="text-sm font-bold text-text num">{money(c.amount)}</span>}
            {c.lines_count > 0 && <span className="flex items-center gap-0.5" title="تعداد محصول"><Package size={12} aria-hidden />{faDigits(c.lines_count)}</span>}
          </span>
          <span>{c.age}</span>
        </div>
        {progress && c.stage_progress && (
          <div className="h-1 rounded bg-ov" title={`${c.stage} (${faDigits(c.stage_progress.index)} از ${faDigits(c.stage_progress.total)})`}>
            <div className="h-1 rounded bg-accent" style={{ width: `${(100 * c.stage_progress.index) / c.stage_progress.total}%` }} />
          </div>
        )}
        <div className="flex items-center justify-between">
          <HealthIcons h={c.health} />
          {c.owner && <Avatar name={c.owner} size={24} />}
        </div>
      </div>
    </div>
  );
}
