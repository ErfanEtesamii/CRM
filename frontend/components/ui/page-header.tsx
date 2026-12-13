import type { ReactNode } from "react";
import { cn } from "./cn";

/** Same header on every page: title, one line of help, primary action at the end, optional tabs underneath. */
export function PageHeader({ title, description, actions, tabs, className }: { title: ReactNode; description?: ReactNode; actions?: ReactNode; tabs?: ReactNode; className?: string }) {
  return (
    <header className={cn("mb-5", className)}>
      <div className="flex flex-wrap items-center gap-3">
        <div className="min-w-0 flex-1">
          <h1 className="text-xl font-bold leading-tight sm:text-[28px]">{title}</h1>
          {description && <p className="mt-1 max-w-[70ch] text-sm text-hint">{description}</p>}
        </div>
        {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
      </div>
      {tabs && <div className="mt-4">{tabs}</div>}
    </header>
  );
}
