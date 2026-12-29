"use client";
import type { ReactNode } from "react";
import { cn } from "./cn";
import { Tip } from "./tip";

/** The only page header in the app: the title and its actions. `description` is a tip on the title, `note` is live information worth reading. */
export function PageHeader({ title, description, note, actions, tabs, className }: { title: ReactNode; description?: string; note?: ReactNode; actions?: ReactNode; tabs?: ReactNode; className?: string }) {
  return (
    <header className={cn("mb-4", className)}>
      <div className="flex min-h-9 flex-wrap items-center gap-x-4 gap-y-2">
        <div className="flex min-w-[10rem] flex-1 flex-wrap items-baseline gap-x-5 gap-y-1">
          <h1><Tip text={description}>{title}</Tip></h1>
          {note && <div className="text-sm text-hint">{note}</div>}
        </div>
        {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
      </div>
      {tabs && <div className="mt-3">{tabs}</div>}
    </header>
  );
}
