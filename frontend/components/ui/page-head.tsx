"use client";
// One line per page: title, extras and the main button. Inside a panel the title is already in the tab row, so the
// buttons move up into that row instead of taking a line of their own.
import { usePathname } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { hubOf } from "@/components/shell/hubs";
import { cn } from "./cn";

export function PageHead({ title, description, tags, actions, tabs, className }: {
  title: ReactNode; description?: ReactNode; tags?: ReactNode; actions?: ReactNode; tabs?: ReactNode; className?: string;
}) {
  const inPanel = !!hubOf(usePathname());
  const [slot, setSlot] = useState<HTMLElement | null>(null);
  useEffect(() => { setSlot(inPanel ? document.getElementById("hub-actions") : null); }, [inPanel]);
  if (inPanel) return (
    <>
      <h1 className="sr-only">{title}</h1>
      {(tags || tabs) && <div className={cn("flex flex-wrap items-center gap-2", className)}>{tags}{tabs}</div>}
      {actions && slot && createPortal(actions, slot)}
    </>
  );
  return (
    <header className={cn("mb-4 flex min-h-10 flex-wrap items-center gap-x-4 gap-y-2", className)}>
      <h1 className="text-lg font-bold leading-tight sm:text-xl" title={typeof description === "string" ? description : undefined}>{title}</h1>
      {tags}
      {tabs && <div className="min-w-0">{tabs}</div>}
      {actions && <div className="ms-auto flex flex-wrap items-center gap-2">{actions}</div>}
    </header>
  );
}
