"use client";
/* Copy rule for the whole app: the screen shows names, numbers and actions. Anything that EXPLAINS goes in a tip and
   appears when the pointer rests on the thing itself. Only a warning about something that cannot be undone, reaches a
   customer, or is shown once stays on the page. */
import { useCallback, useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { cn } from "./cn";

type Box = { top: number; bottom: number; right: number };

function Bubble({ at, text }: { at: Box; text: string }) {
  const ref = useRef<HTMLDivElement>(null);
  const [pos, setPos] = useState<{ top: number; left: number } | null>(null);
  useLayoutEffect(() => {
    const r = ref.current!.getBoundingClientRect();
    const left = Math.max(8, Math.min(at.right - r.width, window.innerWidth - r.width - 8));
    const top = at.bottom + 6 + r.height > window.innerHeight - 8 ? Math.max(8, at.top - r.height - 6) : at.bottom + 6;
    setPos({ top, left });
  }, [at, text]);
  return createPortal(
    <div ref={ref} role="tooltip" style={{ top: pos?.top ?? 0, left: pos?.left ?? 0, visibility: pos ? "visible" : "hidden" }}
      className="pointer-events-none fixed z-[120] w-max max-w-[min(18rem,calc(100vw-1rem))] rounded-md border border-line bg-card px-3 py-2 text-xs font-normal leading-6 text-text shadow-pop">{text}</div>,
    document.body);
}

function useTip(text?: string) {
  const [at, setAt] = useState<Box | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const hide = useCallback(() => { if (timer.current) clearTimeout(timer.current); setAt(null); }, []);
  const show = useCallback((el: Element, wait = 350) => {
    if (timer.current) clearTimeout(timer.current);
    timer.current = setTimeout(() => { const r = el.getBoundingClientRect(); setAt({ top: r.top, bottom: r.bottom, right: r.right }); }, wait);
  }, []);
  useEffect(() => () => { if (timer.current) clearTimeout(timer.current); }, []);
  useEffect(() => {
    if (!at) return;
    const key = (e: KeyboardEvent) => e.key === "Escape" && hide();
    window.addEventListener("scroll", hide, true); window.addEventListener("keydown", key);
    return () => { window.removeEventListener("scroll", hide, true); window.removeEventListener("keydown", key); };
  }, [at, hide]);
  return { show, hide, bubble: at && text ? <Bubble at={at} text={text} /> : null };
}

/** Wraps the words it explains. `passive`: inside a link, button or label, where it must not be a tab stop of its own. */
export function Tip({ text, children, className, passive }: { text?: string; children: ReactNode; className?: string; passive?: boolean }) {
  const t = useTip(text);
  if (!text) return <>{children}</>;
  return (
    <span className={cn(!passive && "cursor-help rounded-sm", className)} aria-description={text} tabIndex={passive ? undefined : 0}
      onMouseEnter={(e) => t.show(e.currentTarget)} onMouseLeave={t.hide} onFocus={(e) => !passive && t.show(e.currentTarget, 0)} onBlur={t.hide}>
      {children}{t.bubble}
    </span>
  );
}

/** Put after the words it explains: the whole line around it becomes the hover target. The small «i» only shows on touch screens and for the keyboard. */
export function Info({ text }: { text: string }) {
  const ref = useRef<HTMLButtonElement>(null);
  const { show, hide, bubble } = useTip(text);
  useEffect(() => {
    const el = ref.current?.parentElement;
    if (!el) return;
    const on = () => show(el);
    el.addEventListener("mouseenter", on); el.addEventListener("mouseleave", hide);
    return () => { el.removeEventListener("mouseenter", on); el.removeEventListener("mouseleave", hide); };
  }, [show, hide]);
  return (
    <>
      <button ref={ref} type="button" aria-label={text} onClick={(e) => { e.preventDefault(); show(e.currentTarget, 0); }} onFocus={(e) => show(e.currentTarget, 0)} onBlur={hide}
        className="ms-1 hidden h-4 w-4 shrink-0 items-center justify-center rounded-full border border-line align-middle text-[10px] font-normal text-hint [@media(hover:none)]:inline-flex">i</button>
      {bubble}
    </>
  );
}
