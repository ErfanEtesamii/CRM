import type { ReactNode } from "react";
import { cn } from "./cn";

/** Same hero on every page (matches Glance): accent stripe, title, one line of help, actions at the end, optional tabs inside the card. */
export function PageHeader({ title, description, actions, tabs, className }: { title: ReactNode; description?: ReactNode; actions?: ReactNode; tabs?: ReactNode; className?: string }) {
  return (
    <header className={cn("relative mb-4 overflow-hidden rounded-2xl border border-line bg-gradient-to-bl from-brand-soft via-card to-card p-3 shadow-sm sm:p-4", className)}>
      <span aria-hidden className="absolute inset-x-0 top-0 h-1.5 bg-gradient-to-l from-accent via-brand to-teal" />
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2 pt-1">
        <div className="min-w-0 flex-1">
          <h1 className="text-lg font-bold leading-tight sm:text-2xl">{title}</h1>
          {description && <p className="mt-0.5 max-w-[70ch] text-xs text-hint sm:text-sm">{description}</p>}
        </div>
        {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
      </div>
      {tabs && <div className="mt-3">{tabs}</div>}
    </header>
  );
}
