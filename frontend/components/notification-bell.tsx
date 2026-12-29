"use client";
import { useEffect, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { AtSign, Bell, BellOff, Check, CheckCheck, Link2, ListChecks, Shield, Sparkles, UserCheck2 } from "lucide-react";
import { api } from "@/lib/api";
import { faDigits } from "@/lib/fa";
import { ago } from "@/lib/jalali";
import { cn } from "@/components/ui";

const TABS: [string, string][] = [
  ["all", "همه"], ["unread", "خوانده‌نشده"], ["assigned_to_me", "واگذارشده"], ["comments", "نظرها"],
  ["related", "مرتبط"], ["activities", "فعالیت‌ها"], ["system", "سیستمی"], ["security", "امنیتی"],
];

const CAT_ICON: Record<string, any> = {
  assigned_to_me: UserCheck2, mention: AtSign, related: Link2, activity_note: ListChecks, system: Sparkles, security: Shield,
};
const CAT_TONE: Record<string, string> = {
  assigned_to_me: "bg-brand-soft text-brand", mention: "bg-warning-soft text-warning", related: "bg-info-soft text-info",
  activity_note: "bg-success-soft text-success", system: "bg-ov text-hint", security: "bg-danger-soft text-danger",
};

export default function NotificationBell() {
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const [tab, setTab] = useState("all");
  const ref = useRef<HTMLDivElement>(null);
  const q = useQuery({ queryKey: ["notifications", tab], queryFn: () => api(`/notifications?tab=${tab}`), refetchInterval: 45_000 });
  const counts = q.data?.counts ?? { unread: 0, important: 0 };
  const items: any[] = q.data?.items ?? [];

  useEffect(() => {
    const close = (e: MouseEvent) => ref.current && !ref.current.contains(e.target as Node) && setOpen(false);
    const esc = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", close); document.addEventListener("keydown", esc);
    return () => { document.removeEventListener("mousedown", close); document.removeEventListener("keydown", esc); };
  }, []);

  async function mark(ids: string[] | null, read: boolean) {
    await api("/notifications/mark", { method: "POST", json: { ids, read } });
    qc.invalidateQueries({ queryKey: ["notifications"] });
  }

  return (
    <div className="relative flex h-10 w-10 shrink-0 items-center" ref={ref}>
      <button aria-label="اعلان‌ها" title={counts.unread > 0 ? `${faDigits(counts.unread)} اعلان خوانده‌نشده` : "اعلان‌ها"} aria-expanded={open} onClick={() => setOpen(!open)}
        className={cn("relative flex h-10 w-10 items-center justify-center rounded-xl transition hover:bg-ov", open && "bg-ov")}>
        <Bell size={20} className={"text-hint"} />
        {counts.unread > 0 && (
          <span aria-hidden className={cn("absolute left-1.5 top-1.5 h-2 w-2 rounded-full ring-2 ring-card", counts.important ? "bg-danger-solid" : "bg-brand")} />
        )}
      </button>
      {open && (
        <div className="absolute left-0 top-12 z-40 flex max-h-[75vh] w-[23rem] flex-col overflow-hidden rounded-2xl border border-line bg-card shadow-2xl animate-in fade-in zoom-in-95 duration-150">
          <div className="flex items-center justify-between border-b border-line px-4 py-3">
            <h3 className="flex items-center gap-1.5 font-bold">اعلان‌ها {counts.unread > 0 && <span className="rounded-full bg-brand-soft px-1.5 py-0.5 text-[11px] font-bold text-brand">{faDigits(counts.unread)} خوانده‌نشده</span>}</h3>
            <button disabled={!counts.unread} onClick={() => mark(null, true)}
              className="flex items-center gap-1 rounded-lg px-2 py-1 text-xs font-medium text-brand hover:bg-brand-soft disabled:opacity-40 disabled:hover:bg-transparent">
              <CheckCheck size={14} /> همه خوانده شد
            </button>
          </div>
          <div className="flex gap-1 overflow-x-auto border-b border-line px-2 py-2">
            {TABS.map(([k, l]) => (
              <button key={k} onClick={() => setTab(k)}
                className={cn("shrink-0 rounded-lg px-2.5 py-1 text-xs font-medium transition", tab === k ? "bg-brand text-brand-on" : "text-hint hover:bg-ov")}>{l}</button>
            ))}
          </div>
          <ul className="flex-1 overflow-auto">
            {items.length === 0 && (
              <li className="flex flex-col items-center gap-2 p-10 text-center text-sm text-hint">
                <BellOff size={28} className="opacity-40" /> اعلانی در این بخش نیست.
              </li>
            )}
            {items.map((n) => {
              const Icon = CAT_ICON[n.category] ?? Sparkles;
              return (
                <li key={n.id} className={cn("group relative flex gap-2.5 border-b border-line/60 px-4 py-3 text-sm transition hover:bg-ov", !n.read && "bg-brand-soft/40")}>
                  {!n.read && <span className="absolute right-1.5 top-4 h-1.5 w-1.5 rounded-full bg-brand" />}
                  <span className={cn("grid h-8 w-8 shrink-0 place-items-center rounded-lg", CAT_TONE[n.category] ?? "bg-ov text-hint")}><Icon size={15} /></span>
                  <div className="min-w-0 flex-1">
                    <a href={n.link || "#"} className={cn("block truncate font-medium hover:text-brand", !n.read && "font-bold")}>{n.title}</a>
                    {n.body && <p className="mt-0.5 line-clamp-2 text-xs text-hint">{n.body}</p>}
                    <p className="mt-1 text-[11px] text-hint">{n.category_label} · {ago(n.created_at)}</p>
                  </div>
                  <button title={n.read ? "علامت‌گذاری به‌عنوان نخوانده" : "خواندم"} onClick={() => mark([n.id], !n.read)}
                    className="shrink-0 self-start rounded-md p-1 text-hint opacity-0 transition hover:bg-card2 hover:text-brand group-hover:opacity-100">
                    <Check size={14} />
                  </button>
                </li>
              );
            })}
          </ul>
        </div>
      )}
    </div>
  );
}
