"use client";
// Segmented tab bar used by multi-section settings pages (SMS, automation, club).
import type { LucideIcon } from "lucide-react";
import { cn } from "@/components/ui";

export type SegItem = { key: string; label: string; icon?: LucideIcon };

export function SegTabs({ items, value, onChange }: { items: SegItem[]; value: string; onChange: (k: string) => void }) {
  return (
    <div role="tablist" className="flex flex-wrap gap-1 rounded-2xl border border-line bg-card2 p-1.5">
      {items.map(({ key, label, icon: I }) => {
        const on = key === value;
        return (
          <button key={key} role="tab" aria-selected={on} onClick={() => onChange(key)}
            className={cn("inline-flex min-h-10 items-center gap-2 rounded-xl px-4 text-sm transition duration-200",
              on ? "bg-card font-extrabold text-brand shadow-md ring-1 ring-line" : "font-medium text-hint hover:bg-ov hover:text-text")}>
            {I && <span className={cn("flex h-6 w-6 items-center justify-center rounded-lg", on ? "bg-accent text-on-accent" : "bg-ov")}><I size={14} aria-hidden /></span>}
            {label}
          </button>
        );
      })}
    </div>
  );
}
