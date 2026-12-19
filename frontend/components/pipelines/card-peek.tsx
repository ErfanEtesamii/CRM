"use client";
// «در یک نگاه»: the eye button on a kanban card opens the deal's key facts without leaving the board.
import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { CalendarClock, Eye, Package, Percent, Phone, UserRound, X } from "lucide-react";
import { api } from "@/lib/api";
import { faDigits, money } from "@/lib/fa";
import { jDate, jDateTime } from "@/lib/jalali";
import { KIND, type Card } from "@/lib/pipelines";
import { Badge, Num, Skeleton } from "@/components/ui";

export default function CardPeek({ c }: { c: Card }) {
  const [open, setOpen] = useState(false);
  const router = useRouter();
  const ref = useRef<HTMLDivElement>(null);
  const pop = useRef<HTMLDivElement>(null);
  const [pos, setPos] = useState<{ top: number; left: number }>({ top: 0, left: 0 });
  const q = useQuery<any>({ queryKey: ["item", c.id, "peek"], queryFn: () => api(`/items/${c.id}`), enabled: open, staleTime: 30_000 });
  useEffect(() => {
    if (!open) return;
    const d = (e: MouseEvent) => { if (!ref.current?.contains(e.target as Node) && !pop.current?.contains(e.target as Node)) setOpen(false); };
    const k = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", d); document.addEventListener("keydown", k);
    return () => { document.removeEventListener("mousedown", d); document.removeEventListener("keydown", k); };
  }, [open]);
  const it = q.data;
  const row = (icon: React.ReactNode, label: string, value: React.ReactNode) => (
    <div className="flex items-center gap-2 text-xs"><span className="text-hint" aria-hidden>{icon}</span><span className="w-24 shrink-0 text-hint">{label}</span><span className="min-w-0 flex-1 truncate font-medium">{value}</span></div>);
  return (
    <div ref={ref} className="absolute left-1.5 top-1.5 z-10" onPointerDown={(e) => e.stopPropagation()}>
      <button type="button" aria-label="در یک نگاه" title="در یک نگاه" aria-expanded={open}
        onClick={(e) => {
          e.preventDefault(); e.stopPropagation();
          const r = (e.currentTarget as HTMLElement).getBoundingClientRect();
          const w = 288, h = 380;
          setPos({ left: Math.max(8, Math.min(r.left, window.innerWidth - w - 8)), top: r.bottom + h > window.innerHeight ? Math.max(8, r.top - h) : r.bottom + 4 });
          setOpen((o) => !o);
        }}
        className="flex h-7 w-7 items-center justify-center rounded-lg bg-card/90 text-hint opacity-0 shadow-sm transition hover:text-brand focus-visible:opacity-100 group-hover:opacity-100 max-lg:opacity-100"><Eye size={14} /></button>
      {open && createPortal(
        <div ref={pop} role="dialog" aria-label={`در یک نگاه: ${c.title}`} dir="rtl" style={{ top: pos.top, left: pos.left }} onClick={(e) => e.stopPropagation()} onPointerDown={(e) => e.stopPropagation()}
          className="fixed z-50 w-72 animate-pop cursor-default space-y-2 rounded-2xl border border-line bg-card2 p-3 text-start text-text shadow-pop">
          <div className="flex items-start gap-2"><b className="min-w-0 flex-1 text-sm leading-6">{c.title}</b>
            <button type="button" aria-label="بستن" onClick={(e) => { e.preventDefault(); setOpen(false); }} className="text-hint hover:text-text"><X size={14} /></button></div>
          <div className="flex flex-wrap gap-1"><Badge tone="brand">#<Num>{faDigits(c.number)}</Num></Badge><Badge>{c.stage_emoji} {c.stage}</Badge>{it?.payment_status && c.kind === "deal" && <Badge tone={it.payment_status === "paid" ? "success" : "warning"}>{it.payment_statuses?.[it.payment_status] ?? it.payment_status}</Badge>}</div>
          {!it ? <div className="space-y-2"><Skeleton /><Skeleton className="w-2/3" /><Skeleton className="w-1/2" /></div> : <div className="space-y-1.5">
            {it.person && row(<UserRound size={13} />, "شخص", it.person.name)}
            {it.person?.phones?.[0] && row(<Phone size={13} />, "موبایل", <button type="button" onClick={() => { window.location.href = `tel:${it.person.phones[0].norm}`; }} className="hover:text-brand"><bdi dir="ltr">{faDigits(it.person.phones[0].number)}</bdi></button>)}
            {c.kind === "deal" && row(<Package size={13} />, "مبلغ", <Num>{money(it.amount)}</Num>)}
            {c.kind === "deal" && it.probability != null && row(<Percent size={13} />, "احتمال موفقیت", <Num>{`${faDigits(it.probability)}٪`}</Num>)}
            {row(<CalendarClock size={13} />, "فعالیت بعدی", it.next_activity_at ? <Num>{jDateTime(it.next_activity_at)}</Num> : <span className="text-warning">ندارد</span>)}
            {it.expected_close_date && row(<CalendarClock size={13} />, "بستن احتمالی", <Num>{jDate(it.expected_close_date)}</Num>)}
            {it.profile && row(<CalendarClock size={13} />, "سن / غیرفعال", <span><Num>{faDigits(it.profile.age_days)}</Num> روز / <span className={it.profile.inactive_alert ? "text-danger" : ""}><Num>{faDigits(it.profile.inactive_days)}</Num> روز</span></span>)}
            {it.source && row(<UserRound size={13} />, "شیوه آشنایی", it.source)}
            {it.lines?.length > 0 && <div className="rounded-lg bg-ov p-1.5 text-[11px]">{it.lines.slice(0, 3).map((l: any, i: number) => <div key={i} className="flex gap-1"><span className="min-w-0 flex-1 truncate">{l.title}</span><Num>{`× ${faDigits(l.qty)}`}</Num></div>)}{it.lines.length > 3 && <div className="text-hint">و <Num>{faDigits(it.lines.length - 3)}</Num> قلم دیگر</div>}</div>}
            {it.description && <p className="line-clamp-3 text-[11px] leading-5 text-hint">{it.description}</p>}
          </div>}
          <button type="button" onClick={() => router.push(`${KIND[c.kind].base}/${c.id}`)} className="block w-full rounded-xl bg-brand-soft py-1.5 text-center text-xs font-bold text-brand hover:bg-accent hover:text-on-accent">باز کردن</button>
        </div>, document.body)}
    </div>
  );
}
