"use client";
// Two helpers of the desktop side rail (as in Didar): the name of an icon shown at once to the left of the pointed item,
// and the «بیشتر» panel that opens beside the rail instead of unfolding inside it.
import { useEffect, useRef, useState, type FocusEvent, type MouseEvent, type RefObject } from "react";
import Link from "next/link";
import { createPortal } from "react-dom";
import { LayoutList, X } from "lucide-react";
import { cn } from "@/components/ui";
import { isActive, type NavItem } from "@/components/nav";

/** `tip(label)` gives the handlers for one item; with `enabled` off (labels already visible) it does nothing. */
export function useRailTip(enabled: boolean) {
  const [at, setAt] = useState<{ label: string; top: number; right: number } | null>(null);
  const show = (label: string) => (e: MouseEvent<HTMLElement> | FocusEvent<HTMLElement>) => {
    const r = e.currentTarget.getBoundingClientRect();
    setAt({ label, top: r.top + r.height / 2, right: window.innerWidth - r.left + 10 });
  };
  const hide = () => setAt(null);
  const tip = (label: string) => (enabled ? { onMouseEnter: show(label), onFocus: (e: FocusEvent<HTMLElement>) => { if (e.currentTarget.matches(":focus-visible")) show(label)(e); }, onMouseLeave: hide, onBlur: hide, onMouseDown: hide } : {});
  const bubble = enabled && at
    ? createPortal(
        <div role="tooltip" style={{ top: at.top, right: at.right }}
          className="pointer-events-none fixed z-[120] -translate-y-1/2 whitespace-nowrap rounded-lg bg-text px-3 py-1.5 text-xs font-bold text-bg shadow-pop">{at.label}</div>,
        document.body)
    : null;
  return { tip, bubble, hide };
}

export function MoreFlyout({ title, items, path, anchor, onClose, onNavigate, onCustomize }: {
  title: string; items: NavItem[]; path: string; anchor: RefObject<HTMLElement | null>;
  onClose: () => void; onNavigate?: () => void; onCustomize?: () => void;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const [right, setRight] = useState<number | null>(null);
  const close = useRef(onClose);
  close.current = onClose;
  useEffect(() => {
    // follow the rail's edge, also while it folds or unfolds
    const rail = anchor.current?.closest("aside");
    if (!rail) return;
    const place = () => setRight(window.innerWidth - rail.getBoundingClientRect().left + 8);
    place();
    const ro = new ResizeObserver(place);
    ro.observe(rail);
    window.addEventListener("resize", place);
    const outside = (e: globalThis.MouseEvent) => { const t = e.target as Node; if (!ref.current?.contains(t) && !anchor.current?.contains(t)) close.current(); };
    const key = (e: KeyboardEvent) => e.key === "Escape" && close.current();
    document.addEventListener("mousedown", outside);
    document.addEventListener("keydown", key);
    return () => { ro.disconnect(); window.removeEventListener("resize", place); document.removeEventListener("mousedown", outside); document.removeEventListener("keydown", key); };
  }, [anchor]);
  if (right === null) return null;
  const row = "flex min-h-11 w-full items-center gap-3 rounded-xl px-3 text-sm transition";
  return createPortal(
    <div ref={ref} role="dialog" aria-label={title} style={{ right, background: "var(--rail)" }}
      className="fixed bottom-3 top-3 z-40 hidden w-64 flex-col rounded-3xl border border-rail-on text-rail-text shadow-pop animate-in fade-in slide-in-from-right-4 duration-150 lg:flex">
      <div className="flex items-center justify-between border-b border-rail-on px-4 py-3">
        <b className="text-sm text-rail-fg">{title}</b>
        <button type="button" onClick={onClose} aria-label="بستن" className="flex h-8 w-8 items-center justify-center rounded-lg hover:bg-rail-hover hover:text-rail-fg"><X size={16} aria-hidden /></button>
      </div>
      <ul className="rail-scroll flex-1 space-y-1 overflow-y-auto p-3">
        {items.map((it) => {
          const on = isActive(path, it);
          return (
            <li key={it.href}>
              <Link href={it.href} onClick={() => { onClose(); onNavigate?.(); }} aria-current={on ? "page" : undefined}
                className={cn(row, on ? "bg-rail-on font-bold text-rail-fg" : "hover:bg-rail-hover hover:text-rail-fg")}>
                <it.icon size={18} aria-hidden /><span className="truncate">{it.label}</span>
              </Link>
            </li>
          );
        })}
      </ul>
      {onCustomize && (
        <div className="border-t border-rail-on p-3">
          <button type="button" onClick={() => { onClose(); onCustomize(); }} className={cn(row, "hover:bg-rail-hover hover:text-rail-fg")}><LayoutList size={18} aria-hidden />شخصی‌سازی منو</button>
        </div>
      )}
    </div>,
    document.body);
}
