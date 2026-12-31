// Pieces shared by the club dashboard blocks: the member filter, tier colours and the section frame.
import type { ReactNode } from "react";
import type { LucideIcon } from "lucide-react";
import { faDigits, toAsciiDigits } from "@/lib/fa";
import { cn } from "@/components/ui";

export const NO_FILTER = { segment: "", tier: "", from: "", to: "", min: "", max: "", omin: "", omax: "", idle: "", month: "", joined: "" };
export type Filter = typeof NO_FILTER;
export const MONTHS = ["فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور", "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند"];

export const count = (v: number) => faDigits((v ?? 0).toLocaleString("en-US").replace(/,/g, "٬"));
export const pct = (v: number) => `${faDigits(Math.round((v ?? 0) * 100))}٪`;
/** amount typed in Toman (Persian or Latin digits, with separators) -> digits only */
export const digits = (v: string) => toAsciiDigits(v).replace(/\D/g, "");
export const grouped = (v: string) => (v ? count(Number(v)) : "");

/** Tier colours are data (editable in the club settings); the chart tokens cover a tier without one. */
export const tierColor = (t: { color?: string | null } | undefined, i = 0) => t?.color || `var(--chart-${(i % 6) + 1})`;
/** a see-through shade of any colour, token or hex */
export const tint = (c: string, percent: number) => `color-mix(in srgb, ${c} ${percent}%, transparent)`;

/** Something that reacts to the pointer and the keyboard looks like it. */
export const pressable = "cursor-pointer transition duration-200 ease-out hover:-translate-y-0.5 hover:border-accent hover:shadow-md active:translate-y-0 active:scale-[.99]";

export function Block({ icon: I, title, aside, children, className }: { icon: LucideIcon; title: ReactNode; aside?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={cn("rounded-xl border border-line bg-card p-4 md:p-5", className)}>
      <header className="mb-4 flex items-center gap-3">
        <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-brand-soft text-brand"><I size={18} aria-hidden /></span>
        <h2 className="min-w-0 flex-1 text-sm font-extrabold">{title}</h2>
        {aside}
      </header>
      {children}
    </section>
  );
}
