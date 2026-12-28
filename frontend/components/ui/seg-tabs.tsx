"use client";
// In-page tabs: a plain underlined row.
import type { LucideIcon } from "lucide-react";
import { cn } from "@/components/ui";

export type SegItem = { key: string; label: string; icon?: LucideIcon };

export function SegTabs({ items, value, onChange }: { items: SegItem[]; value: string; onChange: (k: string) => void }) {
  return (
    <div role="tablist" className="flex overflow-x-auto border-b border-line">
      {items.map(({ key, label }) => {
        const on = key === value;
        return (
          <button key={key} role="tab" aria-selected={on} onClick={() => onChange(key)}
            className={cn("-mb-px min-h-10 shrink-0 whitespace-nowrap border-b-2 px-3 text-sm transition", on ? "border-accent font-bold text-text" : "border-transparent text-hint hover:text-text")}>
            {label}
          </button>
        );
      })}
    </div>
  );
}
