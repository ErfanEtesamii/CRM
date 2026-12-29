import type { HTMLAttributes, ReactNode } from "react";
import { cn } from "./cn";

/* Layout rules (one frame per block):
   1. A page is as wide as the shell allows; no per-page max-width.
   2. One border around a block. Things inside it are separated by a line or by space, never by another box.
   3. A filter bar belongs to the list it filters: same Panel.
   4. Nothing reserves room for content that is not there yet (empty side panes, stretched cards). */

/** The one frame. Direct children are divided by a line; a <Card> inside gives up its own border and corners. */
export function Panel({ className, children, ...p }: HTMLAttributes<HTMLDivElement>) {
  return <div className={cn("divide-y divide-line rounded-xl border border-line bg-card [&>section]:rounded-none [&>section]:border-x-0 [&>section]:border-b-0 [&>section:first-child]:border-t-0 [&>section]:bg-transparent", className)} {...p}>{children}</div>;
}

/** Filters and actions above a list, inside the same Panel. */
export function Toolbar({ className, children }: { className?: string; children: ReactNode }) {
  return <div className={cn("flex flex-wrap items-center gap-2 p-3", className)}>{children}</div>;
}
