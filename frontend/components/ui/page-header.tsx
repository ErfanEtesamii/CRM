"use client";
import type { ReactNode } from "react";
import { cn } from "./cn";

/** The only page header in the app: title, one line of help, actions. No card, no icon, no decoration. */
export function PageHeader({ title, description, actions, tabs, className }: { title: ReactNode; description?: ReactNode; actions?: ReactNode; tabs?: ReactNode; className?: string }) {
  return (
    <header className={cn("mb-5", className)}>
      <div className="flex flex-wrap items-center gap-x-4 gap-y-3">
        <div className="min-w-[10rem] flex-1">
          <h1>{title}</h1>
          {description && <p className="mt-0.5 max-w-[95ch] text-sm text-hint">{description}</p>}
        </div>
        {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
      </div>
      {tabs && <div className="mt-3">{tabs}</div>}
    </header>
  );
}
