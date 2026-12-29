"use client";
// My day (کارهای امروز من, SPEC 5.2.3) — the default home page: overdue, today by hour, my open items with no
// next activity (one-click schedule), my stagnant / rotten items, unread mentions, goals (Module 11) and
// club tasks such as VIP birthdays.
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, AtSign, CalendarCheck, CalendarPlus, Gift, HeartPulse, ListChecks, Plus, Sun, Target } from "lucide-react";
import { api } from "@/lib/api";
import { faDigits } from "@/lib/fa";
import { ago } from "@/lib/jalali";
import { Button, Card, CardSkeleton, cn, Glance, Num , Panel } from "@/components/ui";
import { HealthIcons } from "@/components/pipelines/item-card";
import { ActivityLine, useActivityUI } from "@/components/activities/activity-ui";

export default function MyDay() {
  const me = useQuery<any>({ queryKey: ["me"], queryFn: () => api("/auth/me") });
  const d = useQuery<any>({ queryKey: ["my-day"], queryFn: () => api("/my-day"), refetchInterval: 60_000 });
  const goals = useQuery<any[]>({ queryKey: ["goals", "mine"], queryFn: () => api("/analytics/goals?active=true&mine=true") });
  const ui = useActivityUI();
  const day = d.data;
  const myGoals = goals.data ?? [];
  const overdueN = day ? (day.overdue_total ?? day.overdue.length) : 0;
  const jump = (id: string) => document.getElementById(`myday-${id}`)?.scrollIntoView({ behavior: "smooth", block: "start" });
  const goalAvg = myGoals.length ? Math.round(myGoals.reduce((a, g) => a + Math.min(1, g.ratio ?? 0), 0) / myGoals.length * 100) : null;
  const alerts = day ? day.unhealthy.length + day.mentions.length + day.club_tasks.length : 0;
  return (
    <div className="space-y-4">
      {ui.modals}
      <Glance title="کارهای امروز من" icon={Sun} description={`سلام ${me.data?.full_name ?? ""}؛ ${day?.date_text ?? ""}`}
        actions={<Button onClick={() => ui.openNew()}><Plus size={16} aria-hidden /> افزودن فعالیت</Button>}
        groups={day ? [
          { caption: "کارها", tiles: [
            { label: "عقب‌افتاده", value: <Num>{faDigits(overdueN)}</Num>, icon: AlertTriangle, tone: "danger", zero: !overdueN, onClick: () => jump("overdue"), testId: "myday-tab-overdue" },
            { label: "امروز", value: <Num>{faDigits(day.today.length)}</Num>, icon: CalendarCheck, tone: "brand", zero: !day.today.length, onClick: () => jump("today"), testId: "myday-tab-today" },
            { label: "بی‌قدم بعدی", value: <Num>{faDigits(day.no_next.length)}</Num>, icon: ListChecks, tone: "warning", zero: !day.no_next.length, onClick: () => jump("no_next"), testId: "myday-tab-no_next" },
          ] },
          { caption: "پیگیری", tiles: [
            { label: "راکد و فاسد", value: <Num>{faDigits(day.unhealthy.length)}</Num>, icon: HeartPulse, tone: "warning", zero: !day.unhealthy.length, href: "#myday-alerts" },
            { label: "نام‌بردن", value: <Num>{faDigits(day.mentions.length)}</Num>, icon: AtSign, tone: "info", zero: !day.mentions.length, href: "#myday-alerts" },
            { label: "اهداف", value: <Num>{goalAvg === null ? "—" : `${faDigits(goalAvg)}٪`}</Num>, icon: Target, tone: "success", zero: goalAvg === null, href: "/analytics/goals" },
          ] },
        ] : []} />
      {!day ? <CardSkeleton n={4} /> : (
        <div className="grid items-start gap-4 lg:grid-cols-[minmax(0,1fr)_22rem]">
          <Panel>
            <Part id="overdue" title="عقب‌افتاده" n={overdueN} tone="text-danger" empty="هیچ کار عقب‌افتاده‌ای ندارید">
              <div data-testid="myday-overdue">
                {day.overdue.map((a: any) => <ActivityLine key={a.id} a={a} ui={ui} />)}
                {(day.overdue_total ?? 0) > day.overdue.length && <Link href="/activities" className="block py-2 text-center text-xs text-brand">{faDigits(day.overdue_total - day.overdue.length)} مورد دیگر در «فعالیت‌ها»</Link>}
              </div>
            </Part>
            <Part id="today" title="امروز" n={day.today.length} empty="برای امروز فعالیتی ندارید" testId="myday-today">
              <ol>
                {day.today_by_hour.map((g: any) => (
                  <li key={g.hour ?? "none"} className="flex gap-3">
                    <span className="num w-14 shrink-0 pt-3 text-xs font-bold text-hint">{g.hour ? `${faDigits(g.hour)}:۰۰` : "بی‌ساعت"}</span>
                    <div className="min-w-0 flex-1">{g.rows.map((a: any) => <ActivityLine key={a.id} a={a} ui={ui} showDate={false} />)}</div>
                  </li>))}
              </ol>
            </Part>
            <Part id="no_next" title="بی‌قدم بعدی" n={day.no_next.length} tone="text-warning" empty="همه‌ی موارد باز شما قدم بعدی دارند">
              <ul className="divide-y divide-line text-sm" data-testid="myday-no-next">
                {day.no_next.map((it: any) => (
                  <li key={it.id} className="flex items-center gap-2 py-2">
                    <Link href={`/${it.kind === "deal" ? "deals" : "cases"}/${it.id}`} className="min-w-0 flex-1 truncate font-medium hover:text-brand">{it.title}</Link>
                    <span className="text-xs text-hint max-sm:hidden">{it.stage}</span>
                    <HealthIcons h={it.health} />
                    <Button size="sm" variant="outline" onClick={() => ui.openNew({ item: { id: it.id, title: it.title, kind: it.kind } })}><CalendarPlus size={14} aria-hidden /> برنامه</Button>
                  </li>))}
              </ul>
            </Part>
          </Panel>
          <div className="space-y-4">
            <Card title="هشدارها و پیام‌ها" className="scroll-mt-20" action={<span id="myday-alerts" />}>
              {alerts === 0 ? <p className="text-sm text-hint">همه‌چیز مرتب است ✓</p> : <div className="space-y-3 text-sm">
                {day.unhealthy.length > 0 && <div><div className="mb-1 flex items-center gap-1 text-xs font-bold text-hint"><HeartPulse size={13} aria-hidden /> راکد و فاسد</div>
                  <ul className="space-y-1">{day.unhealthy.map((it: any) => <li key={it.id} className="flex items-center gap-2"><Link href={`/${it.kind === "deal" ? "deals" : "cases"}/${it.id}`} className="min-w-0 flex-1 truncate hover:text-brand">{it.title}</Link><HealthIcons h={it.health} /></li>)}</ul></div>}
                {day.mentions.length > 0 && <div><div className="mb-1 flex items-center gap-1 text-xs font-bold text-hint"><AtSign size={13} aria-hidden /> نام‌بردن‌ها</div>
                  <ul className="space-y-1">{day.mentions.map((m: any) => <li key={m.id} className="flex gap-2">{m.link ? <Link href={m.link} className="min-w-0 flex-1 truncate hover:text-brand">{m.title}</Link> : <span className="flex-1 truncate">{m.title}</span>}<span className="shrink-0 text-xs text-hint">{ago(m.created_at)}</span></li>)}</ul></div>}
                {day.club_tasks.length > 0 && <div><div className="mb-1 flex items-center gap-1 text-xs font-bold text-hint"><Gift size={13} aria-hidden /> باشگاه</div>
                  <ul className="space-y-1">{day.club_tasks.map((t: any) => <li key={t.person_id}><Link href={`/people/${t.person_id}`} className="hover:text-brand">🎂 {t.title}</Link></li>)}</ul></div>}
              </div>}
            </Card>
            <Card title="اهداف من" action={<Link href="/analytics/goals" className="text-xs text-brand">همه</Link>}>
              {myGoals.length === 0 ? <p className="text-sm text-hint">هدفی برای شما تعریف نشده است.</p> : (
                <ul className="space-y-3">
                  {myGoals.map((g: any) => (
                    <li key={g.id} className="text-sm">
                      <div className="mb-1 flex items-center gap-2"><span className="min-w-0 flex-1 truncate font-medium">{g.name}</span>
                        <span className={cn("num text-xs font-bold", g.behind ? "text-warning" : "text-success")}>{faDigits(Math.round(Math.min(1, g.ratio ?? 0) * 100))}٪</span></div>
                      <div className="relative h-2 rounded-full bg-ov">
                        <div className={cn("absolute inset-y-0 right-0 rounded-full", g.behind ? "bg-[var(--warn-fill)]" : "bg-accent")} style={{ width: `${Math.min((g.ratio ?? 0) * 100, 100)}%` }} />
                        <div className="absolute -inset-y-0.5 w-0.5 rounded bg-text" style={{ right: `${Math.min(g.elapsed_share * 100, 100)}%` }} title="جایی که امروز باید باشید" />
                      </div>
                      <div className="mt-1 text-xs text-hint"><Num>{faDigits(g.achieved)}</Num> از <Num>{faDigits(g.target)}</Num></div>
                    </li>))}
                </ul>
              )}
            </Card>
          </div>
        </div>
      )}
    </div>
  );
}

/** One list of the day. An empty one takes a single line, not a whole box. */
function Part({ id, title, n, tone, empty, testId, children }: { id: string; title: string; n: number; tone?: string; empty: string; testId?: string; children: React.ReactNode }) {
  return (
    <div id={`myday-${id}`} data-testid={testId} className="scroll-mt-20 px-4 py-3">
      <h2 className="flex items-center gap-2 text-sm font-bold">{title}<span className={cn("num text-xs", n ? tone ?? "text-brand" : "text-hint")}>{faDigits(n)}</span>
        {!n && <span className="ms-auto text-xs font-normal text-hint">{empty}</span>}</h2>
      {n > 0 && <div className="mt-1">{children}</div>}
    </div>
  );
}
