"use client";
import { useEffect, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Bell, Flag } from "lucide-react";
import { api } from "@/lib/api";
import { faDigits } from "@/lib/fa";
import { ago } from "@/lib/jalali";
import { cn } from "@/components/ui";

const TABS: [string, string][] = [
  ["all", "همه"], ["unread", "خوانده‌نشده"], ["assigned_to_me", "واگذارشده به من"], ["comments", "نظرها و نام‌بردن‌ها"],
  ["related", "مرتبط با من"], ["activities", "فعالیت‌ها و یادداشت‌ها"], ["system", "سیستمی"], ["security", "امنیتی"],
];

export default function NotificationBell() {
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const [tab, setTab] = useState("all");
  const ref = useRef<HTMLDivElement>(null);
  const q = useQuery({ queryKey: ["notifications", tab], queryFn: () => api(`/notifications?tab=${tab}`), refetchInterval: 60_000 });
  const counts = q.data?.counts ?? { unread: 0, important: 0 };

  useEffect(() => {
    const close = (e: MouseEvent) => ref.current && !ref.current.contains(e.target as Node) && setOpen(false);
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, []);

  async function mark(ids: string[] | null, read: boolean) {
    await api("/notifications/mark", { method: "POST", json: { ids, read } });
    qc.invalidateQueries({ queryKey: ["notifications"] });
  }

  return (
    <div className="relative flex items-center gap-1" ref={ref}>
      <button aria-label="اعلان‌های مهم" title="اعلان‌های مهم (نام‌بردن و واگذاری)" onClick={() => { setTab("important"); setOpen(true); }}
        className={cn("rounded-lg p-2", counts.important ? "text-red-600" : "text-stone-400")}>
        <Flag size={18} />
      </button>
      <button aria-label="اعلان‌ها" onClick={() => setOpen(!open)} className="relative rounded-lg p-2 hover:bg-stone-100">
        <Bell size={20} />
        {counts.unread > 0 && (
          <span className="absolute -top-0.5 -left-0.5 rounded-full bg-red-600 px-1.5 text-[10px] text-white">{faDigits(counts.unread)}</span>
        )}
      </button>
      {open && (
        <div className="absolute left-0 top-11 z-40 w-96 rounded-xl border bg-white shadow-xl dark:bg-stone-900">
          <div className="flex flex-wrap gap-1 border-b p-2">
            {TABS.map(([k, l]) => (
              <button key={k} onClick={() => setTab(k)} className={cn("rounded px-2 py-1 text-xs", tab === k ? "bg-brand text-white" : "hover:bg-stone-100")}>{l}</button>
            ))}
          </div>
          <div className="flex justify-end p-2">
            <button className="text-xs text-brand underline" onClick={() => mark(null, true)}>همه را خوانده‌شده کن</button>
          </div>
          <ul className="max-h-96 overflow-auto">
            {(q.data?.items ?? []).length === 0 && <li className="p-6 text-center text-sm text-stone-500">اعلانی در این بخش نیست.</li>}
            {(q.data?.items ?? []).map((n: any) => (
              <li key={n.id} className={cn("border-b p-3 text-sm", !n.read && "bg-brand-soft/60")}>
                <div className="flex items-center justify-between gap-2">
                  <a href={n.link || "#"} className="font-medium">{n.important && <Flag size={12} className="ml-1 inline text-red-600" />}{n.title}</a>
                  <button className="text-xs text-stone-500" onClick={() => mark([n.id], !n.read)}>{n.read ? "خوانده‌نشده" : "خواندم"}</button>
                </div>
                {n.body && <p className="mt-1 text-stone-600">{n.body}</p>}
                <p className="mt-1 text-xs text-stone-400">{n.category_label} · {ago(n.created_at)}</p>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
