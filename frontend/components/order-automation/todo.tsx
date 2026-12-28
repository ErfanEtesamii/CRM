"use client";
// The first thing the order page answers: what is left to do today.
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { CheckCircle2, ChevronLeft } from "lucide-react";
import { api } from "@/lib/api";
import { faDigits } from "@/lib/fa";
import { ListSkeleton, cn } from "@/components/ui";

type Task = { key: string; text: string; count: number; action: string; urgent?: boolean; href?: string; go?: () => void };

export default function Todo({ onOpen }: { onOpen: (tab: string, stage?: string) => void }) {
  const q = useQuery<any>({ queryKey: ["ordersync-dashboard", 30], queryFn: () => api("/ordersync/dashboard?days=30"), refetchInterval: 30000 });
  const sms = useQuery<any>({ queryKey: ["ordersync-sms"], queryFn: () => api("/ordersync/sms"), refetchInterval: 30000 });
  if (q.error) return <p className="text-sm text-danger">{(q.error as Error).message}</p>;
  if (!q.data) return <ListSkeleton rows={3} />;
  const d = q.data;
  const first = d.stages[0];
  const c = sms.data?.state?.counts;
  const tasks: Task[] = ([
    { key: "late", text: "پیگیری از موعد گذشته است", count: d.followups.overdue, action: "رسیدگی", urgent: true, go: () => onOpen("followups") },
    { key: "today", text: "پیگیری تا آخر امروز مانده است", count: d.followups.today, action: "دیدن", go: () => onOpen("followups") },
    { key: "new", text: `سفارش هنوز در مرحله‌ی «${first?.name ?? ""}» است`, count: first?.count ?? 0, action: "بررسی", go: () => onOpen("orders", first?.id) },
    { key: "names", text: "اسم مشتری منتظر تأیید شماست", count: c?.review ?? 0, action: "تأیید", href: "/sms/orders" },
    { key: "sms", text: "پیامک سفارش آماده‌ی ارسال است", count: c ? Math.max(0, c.pending - c.review) : 0, action: "ارسال", href: "/sms/orders" },
  ] as Task[]).filter((t) => t.count > 0);

  return (
    <section aria-label="کارهای امروز" className="max-w-3xl space-y-3">
      <h2 className="text-base font-bold">{tasks.length ? "امروز این‌ها مانده" : "کاری نمانده"}</h2>
      {tasks.length === 0 ? <p className="flex items-center gap-2 text-sm text-hint"><CheckCircle2 size={18} className="text-success" aria-hidden />همه‌ی پیگیری‌ها و پیامک‌ها انجام شده‌اند.</p> : (
        <ul className="divide-y divide-line rounded-xl border border-line bg-card">{tasks.map((t) => {
          const row = (
            <>
              <span className={cn("num w-12 shrink-0 text-xl font-bold", t.urgent && "text-danger")}>{faDigits(t.count)}</span>
              <span className="min-w-0 flex-1 text-sm">{t.text}</span>
              <span className="flex shrink-0 items-center gap-1 text-sm font-medium text-brand">{t.action}<ChevronLeft size={15} aria-hidden /></span>
            </>
          );
          const cls = "flex min-h-14 w-full items-center gap-3 px-4 py-2 text-right transition hover:bg-ov";
          return <li key={t.key}>{t.href ? <Link href={t.href} className={cls}>{row}</Link> : <button type="button" onClick={t.go} className={cls}>{row}</button>}</li>;
        })}</ul>
      )}
      <p className="text-sm text-hint">امروز {faDigits(d.today.orders)} سفارش تازه رسیده است.</p>
    </section>
  );
}
