"use client";
// A checkbox drawn as a selectable pill (scopes, events, column pickers).
import { Check } from "lucide-react";
import { cn } from "@/components/ui";

export function ToggleChip({ checked, onChange, children, dir }: { checked: boolean; onChange: (v: boolean) => void; children: React.ReactNode; dir?: "ltr" | "rtl" }) {
  return (
    <label dir={dir} className={cn("inline-flex cursor-pointer select-none items-center gap-1.5 rounded-full border px-3 py-1.5 text-xs transition duration-150 focus-within:ring-2 focus-within:ring-accent",
      checked ? "border-accent bg-brand-soft font-bold text-brand" : "border-line bg-ov text-hint hover:bg-brand-soft hover:text-brand")}>
      <input type="checkbox" className="sr-only" checked={checked} onChange={(e) => onChange(e.target.checked)} />
      {checked && <Check size={12} aria-hidden />}
      {children}
    </label>
  );
}
