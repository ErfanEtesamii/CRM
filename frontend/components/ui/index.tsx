// Design-system primitives built on the AttendanceHub tokens (app/tokens.css). Same exports as before, plus new ones.
"use client";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { AlertTriangle, Check, ChevronDown, Info as InfoIcon, Loader2, Search as SearchIcon, X } from "lucide-react";
import { forwardRef, useEffect, useId, useRef, useState, type ButtonHTMLAttributes, type InputHTMLAttributes, type ReactNode, type SelectHTMLAttributes, type TextareaHTMLAttributes } from "react";
import { cn } from "./cn";
export { cn };
export { ToastProvider, useFlash, useToast } from "./toast";
export { Glance } from "./glance";
export type { GlanceGroup, GlanceTile, GlanceTone } from "./glance";

/* ---------- Num ----------
   Every number, amount, percent, phone and date renders inside this: LTR-isolated with <bdi>, so the bidi
   algorithm never reorders Persian digits next to RTL punctuation (the "·" + number bug). */
export function Num({ children, className }: { children: ReactNode; className?: string }) {
  const content = typeof children === "number" ? String(children).replace(/\d/g, (d) => "۰۱۲۳۴۵۶۷۸۹"[Number(d)]) : (children ?? "");
  // an amount like "۶٬۷۰۰٬۰۰۰ تومان": keep the digits LTR-isolated but let the unit word flow in the RTL line,
  // otherwise the unit lands on the wrong side of the number.
  if (typeof content === "string" && /[\u0621-\u064A\u0670-\u06D3]/.test(content) && content.includes(" ")) {
    const i = content.lastIndexOf(" ");
    return <span className={cn("num whitespace-nowrap", className)}><bdi dir="ltr">{content.slice(0, i)}</bdi> {content.slice(i + 1)}</span>;
  }
  return <bdi dir="ltr" className={cn("num", className)}>{content}</bdi>;
}

/* ---------- Button ---------- */
type BtnProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "secondary" | "ghost" | "outline" | "danger" | "link"; size?: "sm" | "md" | "lg"; loading?: boolean;
};
export function Button({ variant = "primary", size = "md", loading, className, children, disabled, ...p }: BtnProps) {
  return (
    <button
      disabled={disabled || loading}
      className={cn(
        "inline-flex select-none items-center justify-center gap-2 whitespace-nowrap rounded-md font-bold transition duration-150 active:scale-[.98] disabled:cursor-not-allowed disabled:opacity-50",
        size === "sm" && "min-h-8 px-3 text-[13px]", size === "md" && "min-h-10 px-4 text-sm md:min-h-9", size === "lg" && "min-h-11 px-5 text-sm",
        variant === "primary" && "bg-accent text-on-accent hover:bg-accent-dark",
        variant === "secondary" && "bg-card2 text-text hover:bg-ov12",
        variant === "ghost" && "text-text hover:bg-ov",
        variant === "outline" && "border border-line bg-transparent text-text hover:bg-ov",
        variant === "danger" && "bg-danger-solid text-on-solid hover:brightness-110",
        variant === "link" && "min-h-0 px-0 text-brand underline-offset-4 hover:underline",
        className,
      )}
      {...p}
    >
      {loading && <Loader2 size={16} className="animate-spin" aria-hidden />}
      {children}
    </button>
  );
}

/* ---------- Form controls ---------- */
const field = "w-full min-h-10 md:min-h-9 rounded-md border border-transparent bg-field px-3 text-sm text-text transition placeholder:text-hint focus-visible:border-accent aria-[invalid=true]:border-danger-solid disabled:opacity-60";
export function Input({ className, ...p }: InputHTMLAttributes<HTMLInputElement>) { return <input className={cn(field, "py-2", className)} {...p} />; }

/** A search box with a leading icon that never covers the placeholder, and a clear button once there's text
    (the icon sits at the logical start — right in RTL — so it still matches a mirrored LTR layout). */
export const SearchInput = forwardRef<HTMLInputElement, InputHTMLAttributes<HTMLInputElement> & { onClear?: () => void }>(
  ({ className, value, onChange, onClear, ...p }, ref) => (
    <div className={cn("relative", className)}>
      <SearchIcon size={16} aria-hidden className="pointer-events-none absolute start-3.5 top-1/2 -translate-y-1/2 text-hint" />
      <input ref={ref} {...p} value={value} onChange={onChange} className={cn(field, "py-2")} style={{ paddingInlineStart: 38, paddingInlineEnd: value ? 36 : 12, ...p.style }} />
      {!!value && (
        <button type="button" aria-label="پاک کردن" onClick={onClear}
          className="absolute end-2 top-1/2 flex h-5 w-5 -translate-y-1/2 items-center justify-center rounded-full text-hint hover:bg-ov">
          <X size={14} />
        </button>
      )}
    </div>
  ));
SearchInput.displayName = "SearchInput";
export function Select({ className, ...p }: SelectHTMLAttributes<HTMLSelectElement>) { return <select className={cn(field, "w-auto py-2", className)} {...p} />; }
export function Textarea({ className, ...p }: TextareaHTMLAttributes<HTMLTextAreaElement>) { return <textarea className={cn(field, "py-2 leading-7", className)} {...p} />; }
export function Label({ children, htmlFor }: { children: ReactNode; htmlFor?: string }) {
  return <label htmlFor={htmlFor} className="mb-1 block text-sm font-medium text-hint">{children}</label>;
}
/** label + control + hint + error with the aria wiring done once */
export function Field({ label, hint, error, children, className }: { label: string; hint?: string; error?: string; children: (p: { id: string; "aria-describedby"?: string; "aria-invalid"?: boolean }) => ReactNode; className?: string }) {
  const id = useId();
  const desc = error ? `${id}-e` : hint ? `${id}-h` : undefined;
  return (
    <div className={className}>
      <Label htmlFor={id}>{label}</Label>
      {children({ id, "aria-describedby": desc, "aria-invalid": error ? true : undefined })}
      {error ? <p id={`${id}-e`} role="alert" className="mt-1 flex items-center gap-1 text-xs text-danger"><AlertTriangle size={12} aria-hidden />{error}</p>
        : hint ? <p id={`${id}-h`} className="mt-1 text-xs text-hint">{hint}</p> : null}
    </div>
  );
}
export function Switch({ checked, onChange, label }: { checked: boolean; onChange: (v: boolean) => void; label: string }) {
  return (
    <button type="button" role="switch" aria-checked={checked} aria-label={label} onClick={() => onChange(!checked)}
      className={cn("relative h-6 w-11 shrink-0 rounded-full transition", checked ? "bg-accent" : "bg-ov12")}>
      <span className={cn("absolute top-0.5 h-5 w-5 rounded-full bg-[var(--knob)] shadow-sm transition-all", checked ? "right-0.5" : "right-[22px]")} />
    </button>
  );
}

/* ---------- Surfaces ---------- */
export function Card({ className, children, title, action, tone = "base", footer, summary }: {
  className?: string; children: ReactNode; title?: ReactNode; action?: ReactNode; tone?: "base" | "raised" | "flat"; footer?: ReactNode;
  /** With a summary the card is one row (title, current state, «ویرایش») and its form opens on demand. */
  summary?: ReactNode;
}) {
  const [open, setOpen] = useState(false);
  if (summary !== undefined) return (
    <section className={cn("rounded-2xl border border-line bg-card shadow-sm", className, "!space-y-0")}>
      <header className="flex min-h-14 items-center gap-3 px-4 py-2">
        <div className="min-w-0 flex-1">
          <h2 className="title-bar flex items-center gap-2 text-sm font-extrabold">{title}</h2>
          <p className="truncate text-xs text-hint">{summary}</p>
        </div>
        {action}
        <Button type="button" variant="ghost" size="sm" aria-expanded={open} onClick={() => setOpen(!open)}>{open ? "بستن" : "ویرایش"}</Button>
      </header>
      {/* kept mounted so unsaved edits survive closing */}
      <div hidden={!open} className="space-y-3 border-t border-line p-4">{children}{footer}</div>
    </section>
  );
  return (
    <section className={cn("rounded-xl p-4 md:p-5 max-sm:p-3.5",
      tone === "base" && "border border-line bg-card shadow-sm", tone === "raised" && "border border-line bg-card2 shadow-md", tone === "flat" && "border border-line bg-transparent", className)}>
      {(title || action) && (
        <header className="mb-3 flex items-center gap-2">
          {title && <h2 className="title-bar flex-1 text-sm font-extrabold">{title}</h2>}
          {action}
        </header>
      )}
      {children}
      {footer && <footer className="mt-4 border-t border-line pt-3">{footer}</footer>}
    </section>
  );
}

export type Tone = "neutral" | "success" | "warning" | "danger" | "info" | "brand";
const TONES: Record<Tone, string> = {
  neutral: "bg-ov8 text-hint", success: "bg-success-soft text-success", warning: "bg-warning-soft text-warning",
  danger: "bg-danger-soft text-danger", info: "bg-info-soft text-info", brand: "bg-brand-soft text-brand",
};
const DOT: Record<Tone, string> = { neutral: "bg-hint", success: "bg-success", warning: "bg-warning", danger: "bg-danger-solid", info: "bg-info", brand: "bg-brand" };
// legacy tone names are still accepted
const LEGACY: Record<string, Tone> = { stone: "neutral", green: "success", red: "danger", amber: "warning" };
export function Badge({ children, tone = "neutral", dot }: { children: ReactNode; tone?: Tone | "stone" | "green" | "red" | "amber"; dot?: boolean }) {
  const t = (LEGACY[tone] ?? tone) as Tone;
  return (
    <span className={cn("inline-flex items-center gap-1.5 whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-medium", TONES[t])}>
      {dot && <span className={cn("h-1.5 w-1.5 rounded-full", DOT[t])} aria-hidden />}{children}
    </span>
  );
}

/* ---------- States ---------- */
export function Skeleton({ className }: { className?: string }) { return <div aria-hidden className={cn("skeleton h-4 w-full", className)} />; }
export function ListSkeleton({ rows = 5 }: { rows?: number }) {
  return <div role="status" aria-label="در حال بارگذاری" className="space-y-3">{Array.from({ length: rows }, (_, i) => <div key={i} className="flex items-center gap-3"><Skeleton className="h-9 w-9 shrink-0 rounded-full" /><div className="flex-1 space-y-2"><Skeleton className="h-3.5 w-2/3" /><Skeleton className="h-3 w-1/3" /></div></div>)}</div>;
}
export function CardSkeleton({ n = 3 }: { n?: number }) {
  return <div role="status" aria-label="در حال بارگذاری" className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">{Array.from({ length: n }, (_, i) => <div key={i} className="space-y-3 rounded-xl border border-line bg-card p-5"><Skeleton className="h-4 w-1/3" /><Skeleton className="h-8 w-1/2" /><Skeleton className="h-3 w-3/4" /></div>)}</div>;
}
export function Empty({ title, hint, action, icon }: { title: string; hint?: string; action?: ReactNode; icon?: ReactNode }) {
  return (
    <div className="flex flex-col items-center gap-2 px-4 py-8 text-center">
      <span className="mb-1 flex h-10 w-10 items-center justify-center rounded-full bg-brand-soft text-brand" aria-hidden>{icon ?? <InfoIcon size={22} />}</span>
      <p className="font-bold">{title}</p>
      {hint && <p className="max-w-sm text-sm text-hint">{hint}</p>}
      {action && <div className="mt-2">{action}</div>}
    </div>
  );
}
export function ErrorState({ title = "بارگذاری انجام نشد", hint = "ارتباط با سرور برقرار نشد. دوباره تلاش کنید.", onRetry }: { title?: string; hint?: string; onRetry?: () => void }) {
  return (
    <div role="alert" className="flex flex-col items-center gap-2 px-4 py-8 text-center">
      <span className="mb-1 flex h-10 w-10 items-center justify-center rounded-full bg-danger-soft text-danger" aria-hidden><AlertTriangle size={22} /></span>
      <p className="font-bold">{title}</p><p className="max-w-sm text-sm text-hint">{hint}</p>
      {onRetry && <Button variant="secondary" onClick={onRetry} className="mt-2">تلاش دوباره</Button>}
    </div>
  );
}

/* ---------- Overlays ---------- */
function useDialog(open: boolean, onClose: () => void) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const prev = document.activeElement as HTMLElement | null;
    document.body.style.overflow = "hidden";
    const el = ref.current;
    const focusables = () => Array.from(el?.querySelectorAll<HTMLElement>('a[href],button:not([disabled]),input:not([disabled]),select,textarea,[tabindex]:not([tabindex="-1"])') ?? []);
    (focusables()[0] ?? el)?.focus();
    const key = (e: KeyboardEvent) => {
      if (e.key === "Escape") { e.stopPropagation(); onClose(); }
      if (e.key === "Tab") {
        const f = focusables(); if (!f.length) return;
        const first = f[0], last = f[f.length - 1];
        if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
        else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
      }
    };
    document.addEventListener("keydown", key);
    return () => { document.removeEventListener("keydown", key); document.body.style.overflow = ""; prev?.focus?.(); };
  }, [open, onClose]);
  return ref;
}
export function Modal({ open, onClose, title, children, size = "md" }: { open: boolean; onClose: () => void; title: string; children: ReactNode; size?: "sm" | "md" | "lg" }) {
  const ref = useDialog(open, onClose);
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-scrim p-0 sm:items-center sm:p-4" onClick={onClose}>
      <div ref={ref} tabIndex={-1} role="dialog" aria-modal="true" aria-label={title} onClick={(e) => e.stopPropagation()}
        className={cn("max-h-[90vh] w-full animate-pop overflow-y-auto rounded-t-xl border border-line bg-card p-5 shadow-md sm:rounded-xl",
          size === "sm" && "sm:max-w-sm", size === "md" && "sm:max-w-lg", size === "lg" && "sm:max-w-3xl")}>
        <div className="mx-auto mb-3 h-1 w-10 rounded-full bg-ov12 sm:hidden" aria-hidden />
        <div className="mb-4 flex items-center gap-2">
          <h2 className="flex-1 text-lg font-bold">{title}</h2>
          <button aria-label="بستن" onClick={onClose} className="rounded-md p-1.5 text-hint hover:bg-ov hover:text-text"><X size={18} /></button>
        </div>
        {children}
      </div>
    </div>
  );
}
/** side drawer (mobile navigation, detail panels); `side` is the physical edge */
export function Drawer({ open, onClose, title, children, side = "right" }: { open: boolean; onClose: () => void; title: string; children: ReactNode; side?: "right" | "left" }) {
  const ref = useDialog(open, onClose);
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 bg-scrim" onClick={onClose}>
      <div ref={ref} tabIndex={-1} role="dialog" aria-modal="true" aria-label={title} onClick={(e) => e.stopPropagation()}
        className={cn("absolute inset-y-0 flex w-[min(20rem,88vw)] animate-slide flex-col bg-rail text-rail-text shadow-md", side === "right" ? "right-0" : "left-0")}>
        {children}
      </div>
    </div>
  );
}
export function ConfirmDialog({ open, onClose, onConfirm, title, message, confirmLabel = "تأیید", danger, busy }: {
  open: boolean; onClose: () => void; onConfirm: () => void; title: string; message: ReactNode; confirmLabel?: string; danger?: boolean; busy?: boolean;
}) {
  return (
    <Modal open={open} onClose={onClose} title={title} size="sm">
      <p className="mb-5 text-sm text-hint">{message}</p>
      <div className="flex justify-end gap-2">
        <Button variant="ghost" onClick={onClose}>انصراف</Button>
        <Button variant={danger ? "danger" : "primary"} loading={busy} onClick={onConfirm}>{confirmLabel}</Button>
      </div>
    </Modal>
  );
}

/* ---------- Small pieces ---------- */
export function Info({ text }: { text: string }) {
  return (
    <span className="group relative mr-1 inline-flex align-middle">
      <button type="button" aria-label={text} className="flex h-4 w-4 items-center justify-center rounded-full border border-line text-[10px] text-hint hover:text-text focus-visible:text-text">i</button>
      <span role="tooltip" className="pointer-events-none absolute right-0 top-5 z-30 hidden w-56 rounded-md border border-line bg-card2 p-2 text-xs leading-6 text-text shadow-pop group-hover:block group-focus-within:block">{text}</span>
    </span>
  );
}
export function Kbd({ children }: { children: ReactNode }) { return <kbd className="rounded border border-line bg-ov px-1.5 py-0.5 font-sans text-[11px] text-hint" dir="ltr">{children}</kbd>; }
const AV = ["bg-brand-soft text-brand", "bg-teal-soft text-teal", "bg-warning-soft text-warning", "bg-success-soft text-success", "bg-purple-soft text-purple", "bg-info-soft text-info"];
export function Avatar({ name, id, size = 32 }: { name?: string | null; id?: string; size?: number }) {
  const n = (name ?? "؟").trim();
  const words = n.split(/\s+/).filter(Boolean);
  const initials = words.length > 1 ? words[0][0] + words[1][0] : (n[0] || "؟");
  let h = 0; for (const c of id ?? n) h = (h * 31 + c.charCodeAt(0)) >>> 0;
  // profile photo of a staff member: matched by user id, or by name where a list only carries the name
  const users = useQuery<any[]>({ queryKey: ["users"], queryFn: () => api("/users"), staleTime: 60_000 });
  const photo = users.data?.find((u) => (id ? u.id === id : u.full_name === n))?.avatar;
  if (photo) return <img src={photo} alt="" title={n} style={{ width: size, height: size }} className="inline-block shrink-0 rounded-full object-cover" />;
  return <span aria-hidden title={n} style={{ width: size, height: size, fontSize: size * 0.4 }} className={cn("inline-flex shrink-0 items-center justify-center rounded-full font-bold", AV[h % AV.length])}>{initials}</span>;
}
export function Progress({ value, tone = "accent", label }: { value: number; tone?: "accent" | "success" | "warning" | "danger"; label?: string }) {
  const v = Math.max(0, Math.min(100, value));
  const bar = { accent: "bg-accent", success: "bg-success-solid", warning: "bg-warning", danger: "bg-danger-solid" }[tone];
  return <div role="progressbar" aria-valuenow={Math.round(v)} aria-valuemin={0} aria-valuemax={100} aria-label={label} className="h-2 overflow-hidden rounded-full bg-ov8"><div className={cn("h-full rounded-full transition-all duration-300", bar)} style={{ width: `${v}%` }} /></div>;
}
export function Tabs<T extends string>({ value, onChange, items, className }: { value: T; onChange: (v: T) => void; items: { key: T; label: ReactNode }[]; className?: string }) {
  return (
    <div role="tablist" className={cn("inline-flex gap-1 rounded-md bg-ov p-1", className)}>
      {items.map((it) => (
        <button key={it.key} role="tab" aria-selected={value === it.key} onClick={() => onChange(it.key)}
          className={cn("min-h-8 rounded-sm px-3 text-sm font-medium transition", value === it.key ? "bg-card text-text shadow-sm" : "text-hint hover:text-text")}>{it.label}</button>
      ))}
    </div>
  );
}
export function Menu({ trigger, children, align = "end" }: { trigger: ReactNode; children: ReactNode; align?: "start" | "end" }) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const d = (e: MouseEvent) => { if (!ref.current?.contains(e.target as Node)) setOpen(false); };
    const k = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", d); document.addEventListener("keydown", k);
    return () => { document.removeEventListener("mousedown", d); document.removeEventListener("keydown", k); };
  }, [open]);
  return (
    <div ref={ref} className="relative inline-block">
      <button type="button" aria-haspopup="menu" aria-expanded={open} onClick={() => setOpen(!open)} className="rounded-md hover:bg-ov">{trigger}</button>
      {open && <div role="menu" onClick={() => setOpen(false)} className={cn("absolute top-full z-40 mt-1 min-w-48 animate-pop rounded-lg border border-line bg-card2 p-1 shadow-pop", align === "end" ? "left-0" : "right-0")}>{children}</div>}
    </div>
  );
}
export function MenuItem({ children, onClick, danger, href }: { children: ReactNode; onClick?: () => void; danger?: boolean; href?: string }) {
  const cls = cn("flex w-full min-h-10 items-center gap-2 rounded-md px-3 text-sm text-start hover:bg-ov", danger ? "text-danger" : "text-text");
  return href ? <a role="menuitem" href={href} className={cls}>{children}</a> : <button role="menuitem" type="button" onClick={onClick} className={cls}>{children}</button>;
}
export { Check, ChevronDown };
export { JalaliDateInput } from "./jalali-date";
