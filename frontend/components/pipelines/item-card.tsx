"use client";
// Kanban / forecast card (SPEC 4.2.2): tag bar, title, products, person/company, amount, age, owner, health icons.
import Link from "next/link";
import { AlertTriangle, CircleAlert, Hourglass, Leaf, Package } from "lucide-react";
import { faDigits, money } from "@/lib/fa";
import { KIND, type Card } from "@/lib/pipelines";
import { cn } from "@/components/ui";

export function HealthIcons({ h, kind }: { h: Card["health"]; kind?: string }) {
  return (
    <span className="flex items-center gap-1">
      {h.no_next && <AlertTriangle size={14} className="text-amber-500" aria-label="فعالیت بعدی ندارد"><title>فعالیت بعدی ندارد</title></AlertTriangle>}
      {h.overdue && <CircleAlert size={14} className="text-red-600" aria-label="فعالیت عقب‌افتاده"><title>فعالیت عقب‌افتاده</title></CircleAlert>}
      {h.stagnant && <Hourglass size={14} className="text-sky-600" aria-label="راکد"><title>راکد: بیش از حد در این مرحله مانده</title></Hourglass>}
      {h.rotten && <Leaf size={14} className="rotate-180 text-amber-800" aria-label="فاسد شده"><title>فاسد شده: مدت زیادی بدون فعالیت</title></Leaf>}
      {h.score !== null && h.score !== undefined && (
        <span className={cn("inline-block h-2.5 w-2.5 rounded-full", h.score >= 70 ? "bg-green-500" : h.score >= 40 ? "bg-amber-400" : "bg-red-500")}
          title={`امتیاز سلامت ${faDigits(h.score)}`} aria-label={`امتیاز سلامت ${faDigits(h.score)}`} />
      )}
    </span>
  );
}

export default function ItemCard({ c, draggable, onDragStart, progress }: {
  c: Card; draggable?: boolean; onDragStart?: (e: React.DragEvent) => void; progress?: boolean;
}) {
  if (c.masked) {
    return <div className="rounded-lg border border-dashed border-stone-300 bg-stone-50 p-2 text-sm text-stone-500">{c.title} <span className="text-xs">(پنهان)</span></div>;
  }
  const base = KIND[c.kind].base;
  return (
    <div draggable={draggable} onDragStart={onDragStart} data-testid="item-card" data-id={c.id}
      className="group overflow-hidden rounded-lg border border-stone-200 bg-white text-sm shadow-sm hover:shadow dark:border-stone-700 dark:bg-stone-900">
      {c.tags.length > 0 && <div className="flex h-1.5">{c.tags.map((t) => <span key={t.id} className="flex-1" style={{ background: t.color }} title={t.name} />)}</div>}
      <div className="space-y-1 p-2">
        <Link href={`${base}/${c.id}`} className="block font-medium hover:text-brand">{c.title}</Link>
        {(c.person || c.company) && <p className="truncate text-xs text-stone-500">{[c.person, c.company].filter(Boolean).join(" · ")}</p>}
        <div className="flex items-center justify-between text-xs text-stone-500">
          <span className="flex items-center gap-2">
            {c.kind === "deal" && c.amount !== null && <span className="font-medium text-stone-700 dark:text-stone-200">{money(c.amount)}</span>}
            {c.lines_count > 0 && <span className="flex items-center gap-0.5" title="تعداد محصول"><Package size={12} aria-hidden />{faDigits(c.lines_count)}</span>}
          </span>
          <span>{c.age}</span>
        </div>
        {progress && c.stage_progress && (
          <div className="h-1 rounded bg-stone-100" title={`${c.stage} (${faDigits(c.stage_progress.index)} از ${faDigits(c.stage_progress.total)})`}>
            <div className="h-1 rounded bg-brand" style={{ width: `${(100 * c.stage_progress.index) / c.stage_progress.total}%` }} />
          </div>
        )}
        <div className="flex items-center justify-between">
          <HealthIcons h={c.health} />
          {c.owner && <span className="flex h-6 w-6 items-center justify-center rounded-full bg-brand-soft text-[11px] font-bold text-brand" title={c.owner}>{c.owner[0]}</span>}
        </div>
      </div>
    </div>
  );
}
