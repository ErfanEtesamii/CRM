"use client";
// Segmented tab bar used by multi-section settings pages (SMS, automation, club).
import type { LucideIcon } from "lucide-react";
import { cn } from "@/components/ui";

export type SegItem = { key: string; label: string; icon?: LucideIcon };

export function SegTabs({ items, value, onChange }: { items: SegItem[]; value: string; onChange: (k: string) => void }) {
  return (
    <div role="tablist" className="flex gap-1 overflow-x-auto border-b border-line">
      {items.map(({ key, label, icon: I }) => {
        const on = key === value;
        return (
          <button key={key} role="tab" aria-selected={on} onClick={() => onChange(key)}
            className={cn("inline-flex min-h-10 shrink-0 items-center gap-2 border-b-2 px-3 text-sm transition",
              on ? "border-accent font-bold text-brand" : "border-transparent text-hint hover:text-text")}>
            {label}
          </button>
        );
      })}
    </div>
  );
}
