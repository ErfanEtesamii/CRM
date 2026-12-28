"use client";
// The first thing the order page answers: what is left to do today.
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { AlarmClock, CalendarClock, CheckCircle2, ChevronLeft, ListChecks, MessageSquare, PackagePlus, UserCheck, type LucideIcon } from "lucide-react";
import type { ReactNode } from "react";
import { api } from "@/lib/api";
import { faDigits } from "@/lib/fa";
import { ListSkeleton, cn } from "@/components/ui";

type Tone = "danger" | "warning" | "info" | "brand" | "success";
type Task = { key: string; text: string; count: number; action: string; icon: LucideIcon; tone: Tone; href?: string; go?: () => void };

const TONE: Record<Tone, { bg: string; bar: string; ink: string }> = {
  danger: { bg: "bg-danger-soft", bar: "bg-danger", ink: "text-danger" },
  warning: { bg: "bg-warning-soft", bar: "bg-warning", ink: "text-warning" },
  info: { bg: "bg-info-soft", bar: "bg-info", ink: "text-info" },
  brand: { bg: "bg-brand-soft", bar: "bg-brand", ink: "text-brand" },
  success: { bg: "bg-success-soft", bar: "bg-success", ink: "text-success" },
};

export default function Todo({ onOpen, actions }: { onOpen: (tab: string, stage?: string) => void; actions?: ReactNode }) {
  const q = useQuery<any>({ queryKey: ["ordersync-dashboard", 30], queryFn: () => api("/ordersync/dashboard?days=30"), refetchInterval: 30000 });
  const sms = useQuery<any>({ queryKey: ["ordersync-sms"], queryFn: () => api("/ordersync/sms"), refetchInterval: 30000 });
  if (q.error) return <p className="text-sm text-danger">{(q.error as Error).message}</p>;
  if (!q.data) return <ListSkeleton rows={3} />;
  const d = q.data;
  const first = d.stages[0];
  const c = sms.data?.state?.counts;
  const tasks: Task[] = ([
    { key: "late", icon: AlarmClock, tone: "danger", text: "پیگیری از موعد گذشته است", count: d.followups.overdue, action: "رسیدگی", go: () => onOpen("followups") },
    { key: "today", icon: CalendarClock, tone: "warning", text: "پیگیری تا آخر امروز مانده است", count: d.followups.today, action: "دیدن", go: () => onOpen("followups") },
    { key: "new", icon: PackagePlus, tone: "brand", text: `سفارش هنوز در مرحله‌ی «${first?.name ?? ""}» است`, count: first?.count ?? 0, action: "بررسی", go: () => onOpen("orders", first?.id) },
    { key: "names", icon: UserCheck, tone: "info", text: "اسم مشتری منتظر تأیید شماست", count: c?.review ?? 0, action: "تأیید", href: "/sms/orders" },
    { key: "sms", icon: MessageSquare, tone: "success", text: "پیامک سفارش آماده‌ی ارسال است", count: c ? Math.max(0, c.pending - c.review) : 0, action: "ارسال", href: "/sms/orders" },
  ] as Task[]).filter((t) => t.count > 0);

  return (
    <section aria-label="کارهای امروز" className="relative overflow-hidden rounded-2xl border border-line bg-gradient-to-bl from-brand-soft via-card to-card p-3 shadow-sm sm:p-4">
      <span aria-hidden className="absolute inset-x-0 top-0 h-1.5 bg-gradient-to-l from-accent via-brand to-teal" />
      <div className="flex flex-wrap items-center gap-3 pt-1">
        <span aria-hidden className="flex h-11 w-11 shrink-0 items-center justify-center rounded-2xl bg-brand text-brand-on shadow-lift">{tasks.length ? <ListChecks size={20} /> : <CheckCircle2 size={20} />}</span>
        <div className="min-w-[10rem] flex-1">
          <h2 className="text-lg font-bold leading-tight">{tasks.length ? "امروز این‌ها مانده" : "کاری نمانده"}</h2>
          <p className="text-xs text-hint sm:text-sm">{tasks.length ? `امروز ${faDigits(d.today.orders)} سفارش تازه رسیده است.` : "همه‌ی پیگیری‌ها و پیامک‌ها انجام شده‌اند."}</p>
        </div>
        {actions}
      </div>
      {tasks.length > 0 && (
        <ul className="mt-3 grid gap-2.5 sm:grid-cols-2 xl:grid-cols-3">{tasks.map((t) => {
          const tone = TONE[t.tone];
          const tile = (
            <>
              <span aria-hidden className={cn("flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-card shadow-sm", tone.ink)}><t.icon size={20} /></span>
              <span className="min-w-0 flex-1">
                <span className={cn("num block text-2xl font-extrabold leading-tight", tone.ink)}>{faDigits(t.count)}</span>
                <span className="block text-xs text-text sm:text-sm">{t.text}</span>
              </span>
              <span className={cn("flex shrink-0 items-center gap-1 self-end text-xs font-bold", tone.ink)}>{t.action}<ChevronLeft size={14} aria-hidden /></span>
              <span aria-hidden className={cn("absolute inset-x-3 bottom-0 h-0.5 rounded-full opacity-70", tone.bar)} />
            </>
          );
          const cls = cn("relative flex h-full w-full items-center gap-3 rounded-xl border border-transparent p-3 text-right transition duration-150 hover:-translate-y-0.5 hover:border-accent hover:shadow-lift", tone.bg);
          return <li key={t.key}>{t.href ? <Link href={t.href} className={cls}>{tile}</Link> : <button type="button" onClick={t.go} className={cls}>{tile}</button>}</li>;
        })}</ul>
      )}
    </section>
  );
}
