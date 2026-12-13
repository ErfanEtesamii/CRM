"use client";
// My day (کارهای امروز من, SPEC 5.2.3) — the default home page: overdue, today by hour, my open items with no
// next activity (one-click schedule), my stagnant / rotten items, unread mentions, goals (Module 11) and
// club tasks such as VIP birthdays.
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { AtSign, CalendarPlus, Gift, Plus, Target } from "lucide-react";
import { api } from "@/lib/api";
import { faDigits } from "@/lib/fa";
import { ago } from "@/lib/jalali";
import { Button, Card, CardSkeleton, cn, Empty, ListSkeleton } from "@/components/ui";
import { PageHeader } from "@/components/ui/page-header";
import { HealthIcons } from "@/components/pipelines/item-card";
import { ActivityLine, useActivityUI } from "@/components/activities/activity-ui";

const KPI_TONE = { brand: "bg-brand-soft text-brand", danger: "bg-danger-soft text-danger", warning: "bg-warning-soft text-warning", success: "bg-success-soft text-success" } as const;
function Kpi({ href, label, value, tone }: { href: string; label: string; value: number; tone: keyof typeof KPI_TONE }) {
  return (
    <a href={href} className="group flex items-center gap-3 rounded-xl border border-line bg-card p-4 shadow-sm transition duration-150 hover:-translate-y-0.5 hover:shadow-lift">
      <span className={`flex h-12 min-w-12 items-center justify-center rounded-lg px-2 text-2xl font-extrabold num ${KPI_TONE[tone]}`}>{faDigits(value)}</span>
      <span className="text-sm font-medium text-hint group-hover:text-text">{label}</span>
    </a>
  );
}

export default function MyDay() {
  const me = useQuery<any>({ queryKey: ["me"], queryFn: () => api("/auth/me") });
  const d = useQuery<any>({ queryKey: ["my-day"], queryFn: () => api("/my-day"), refetchInterval: 60_000 });
  const goals = useQuery<any[]>({ queryKey: ["goals", "mine"], queryFn: () => api("/analytics/goals?active=true&mine=true") });
  const ui = useActivityUI();
  const day = d.data;
  const myGoals = goals.data ?? [];
  return (
    <div className="space-y-4">
      {ui.modals}
      <PageHeader title="کارهای امروز من" description={`سلام ${me.data?.full_name ?? ""}؛ ${day?.date_text ?? ""}`}
        actions={<Button onClick={() => ui.openNew()}><Plus size={16} aria-hidden /> افزودن فعالیت</Button>} />
      {day && (
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          <Kpi href="#myday-today" label="امروز" value={day.today.length} tone="brand" />
          <Kpi href="#myday-overdue" label="عقب‌افتاده" value={day.overdue_total ?? day.overdue.length} tone={(day.overdue_total ?? day.overdue.length) > 0 ? "danger" : "success"} />
          <Kpi href="#myday-no-next" label="بدون قدم بعدی" value={day.no_next.length} tone={day.no_next.length > 0 ? "warning" : "success"} />
          <Kpi href="#myday-unhealthy" label="راکد و فاسد" value={day.unhealthy.length} tone={day.unhealthy.length > 0 ? "warning" : "success"} />
        </div>
      )}
      {!day ? <CardSkeleton n={4} /> : (
        <div className="grid gap-4 lg:grid-cols-[1fr_22rem]">
          <div className="space-y-4">
            {day.overdue.length > 0 && (
              <Card>
                <h2 id="myday-overdue" className="mb-2 font-bold text-danger" data-testid="myday-overdue">تاریخ گذشته ({faDigits(day.overdue_total ?? day.overdue.length)}){(day.overdue_total ?? 0) > day.overdue.length && <span className="mr-2 text-xs font-normal text-hint">{faDigits(day.overdue.length)} مورد قدیمی‌تر نمایش داده شده؛ بقیه در «فعالیت‌ها»</span>}</h2>
                <div className="space-y-2">{day.overdue.map((a: any) => <ActivityLine key={a.id} a={a} ui={ui} />)}</div>
              </Card>
            )}
            <Card>
              <h2 id="myday-today" className="mb-2 font-bold" data-testid="myday-today">امروز ({faDigits(day.today.length)})</h2>
              {day.today.length === 0 ? <Empty title="برای امروز فعالیتی ندارید" /> : (
                <ol className="space-y-3">
                  {day.today_by_hour.map((g: any) => (
                    <li key={g.hour ?? "none"} className="flex gap-3">
                      <span className="w-14 shrink-0 pt-2 text-xs text-hint">{g.hour ? `${faDigits(g.hour)}:۰۰` : "بدون ساعت"}</span>
                      <div className="flex-1 space-y-2">{g.rows.map((a: any) => <ActivityLine key={a.id} a={a} ui={ui} showDate={false} />)}</div>
                    </li>
                  ))}
                </ol>
              )}
            </Card>
            <Card>
              <h2 id="myday-no-next" className="mb-2 font-bold" data-testid="myday-no-next">موارد باز من بدون فعالیت بعدی ({faDigits(day.no_next.length)})</h2>
              {day.no_next.length === 0 ? <Empty title="همه‌ی موارد باز شما قدم بعدی دارند" hint="هر معامله‌ی باز یک فعالیت برنامه‌ریزی‌شده دارد." /> : (
                <ul className="divide-y text-sm">
                  {day.no_next.map((it: any) => (
                    <li key={it.id} className="flex items-center gap-2 py-2">
                      <Link href={`/${it.kind === "deal" ? "deals" : "cases"}/${it.id}`} className="flex-1 hover:text-brand">{it.title}</Link>
                      <span className="text-xs text-hint">{it.stage}</span>
                      <HealthIcons h={it.health} />
                      <Button variant="outline" className="py-1" onClick={() => ui.openNew({ item: { id: it.id, title: it.title, kind: it.kind } })}>
                        <CalendarPlus size={14} /> برنامه‌ریزی
                      </Button>
                    </li>
                  ))}
                </ul>
              )}
            </Card>
          </div>
          <div className="space-y-4">
            <Card>
              <h2 id="myday-unhealthy" className="mb-2 font-bold">راکد و فاسد</h2>
              {day.unhealthy.length === 0 ? <p className="text-sm text-hint">موردی نیست.</p> : (
                <ul className="space-y-2 text-sm">
                  {day.unhealthy.map((it: any) => (
                    <li key={it.id} className="flex items-center gap-2">
                      <Link href={`/${it.kind === "deal" ? "deals" : "cases"}/${it.id}`} className="flex-1 truncate hover:text-brand">{it.title}</Link>
                      <HealthIcons h={it.health} />
                    </li>
                  ))}
                </ul>
              )}
            </Card>
            <Card>
              <h2 className="mb-2 flex items-center gap-1 font-bold"><AtSign size={16} /> نام‌بردن‌های خوانده‌نشده</h2>
              {day.mentions.length === 0 ? <p className="text-sm text-hint">پیامی نیست.</p> : (
                <ul className="space-y-1 text-sm">{day.mentions.map((m: any) => <li key={m.id}>{m.link ? <Link href={m.link} className="hover:text-brand">{m.title}</Link> : m.title} <span className="text-xs text-hint">{ago(m.created_at)}</span></li>)}</ul>
              )}
            </Card>
            <Card>
              <h2 className="mb-2 flex items-center gap-1 font-bold"><Gift size={16} /> کارهای باشگاه</h2>
              {day.club_tasks.length === 0 ? <p className="text-sm text-hint">امروز تولد مشتری VIP شما نیست.</p> : (
                <ul className="space-y-1 text-sm">{day.club_tasks.map((t: any) => <li key={t.person_id}><Link href={`/people/${t.person_id}`} className="hover:text-brand">🎂 {t.title}</Link></li>)}</ul>
              )}
            </Card>
            <Card>
              <h2 className="mb-2 flex items-center gap-1 font-bold"><Target size={16} /> پیشرفت اهداف</h2>
              {myGoals.length === 0 ? (
                <Empty title="هدفی برای شما تعریف نشده" action={<Link href="/analytics/goals" className="text-sm text-brand">تعریف هدف</Link>} />
              ) : (
                <ul className="space-y-3">
                  {myGoals.map((g: any) => (
                    <li key={g.id} className="text-sm">
                      <div className="mb-1 flex items-center justify-between">
                        <span className="font-medium">{g.name}</span>
                        <span className={cn("text-xs", g.behind ? "text-danger" : "text-success")}>{g.behind ? "عقب از برنامه" : "طبق برنامه یا جلوتر"}</span>
                      </div>
                      <div className="relative h-2 rounded-full bg-ov">
                        <div className="absolute inset-y-0 right-0 rounded-full bg-brand" style={{ width: `${Math.min((g.ratio ?? 0) * 100, 100)}%` }} />
                        <div className="absolute inset-y-0 w-px bg-hint" style={{ right: `${Math.min(g.elapsed_share * 100, 100)}%` }} title="نقطه پیش‌بینی‌شده" />
                      </div>
                      <div className="mt-1 flex justify-between text-xs text-hint">
                        <span>{faDigits(g.achieved)} از {faDigits(g.target)}</span>
                        <span>انتظار: {faDigits(Math.round(g.expected))}</span>
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </Card>
          </div>
        </div>
      )}
    </div>
  );
}
