"use client";
// My day (کارهای امروز من, SPEC 5.2.3) — the default home page: overdue, today by hour, my open items with no
// next activity (one-click schedule), my stagnant / rotten items, unread mentions, goals (Module 11) and
// club tasks such as VIP birthdays.
import Link from "next/link";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { PageHeader } from "@/components/ui/page-header";
import { CalendarPlus, ChevronDown, Plus } from "lucide-react";
import { api } from "@/lib/api";
import { faDigits } from "@/lib/fa";
import { ago } from "@/lib/jalali";
import { Button, Card, CardSkeleton, cn, Glance, Num, Panel, Tip } from "@/components/ui";
import { HealthIcons } from "@/components/pipelines/item-card";
import { ActivityLine, useActivityUI } from "@/components/activities/activity-ui";

export default function MyDay() {
  const d = useQuery<any>({ queryKey: ["my-day"], queryFn: () => api("/my-day"), refetchInterval: 60_000 });
  const goals = useQuery<any[]>({ queryKey: ["goals", "mine"], queryFn: () => api("/analytics/goals?active=true&mine=true") });
  const ui = useActivityUI();
  const day = d.data;
  const myGoals = goals.data ?? [];
  const overdueN = day ? (day.overdue_total ?? day.overdue.length) : 0;
  const [allOverdue, setAllOverdue] = useState(false);
  const side = !!day && (myGoals.length > 0 || day.mentions.length > 0 || day.club_tasks.length > 0);
  return (
    <div className="space-y-4">
      {ui.modals}
      <PageHeader title="کارهای امروز من" note={day?.date_text} actions={<Button onClick={() => ui.openNew()}><Plus size={16} aria-hidden /> افزودن فعالیت</Button>} />
      {!day ? <CardSkeleton n={4} /> : (
        <div className={cn("grid items-start gap-4", side && "lg:grid-cols-[minmax(0,1fr)_20rem]")}>
          <Panel>
            <Part title="امروز" n={day.today.length} empty="کاری ندارید" testId="myday-today">
              <ol>
                {day.today_by_hour.map((g: any) => (
                  <li key={g.hour ?? "none"} className="flex gap-3">
                    <span className="num w-14 shrink-0 pt-3 text-xs font-bold text-hint">{g.hour ? `${faDigits(g.hour)}:۰۰` : "بی‌ساعت"}</span>
                    <div className="min-w-0 flex-1">{g.rows.map((a: any) => <ActivityLine key={a.id} a={a} ui={ui} showDate={false} mine />)}</div>
                  </li>))}
              </ol>
            </Part>
            {overdueN > 0 && <Part title="عقب‌افتاده" n={overdueN}>
              <div data-testid="myday-overdue">
                {day.overdue.slice(0, allOverdue ? undefined : 3).map((a: any) => <ActivityLine key={a.id} a={a} ui={ui} mine />)}
                {!allOverdue && day.overdue.length > 3 ? <button type="button" onClick={() => setAllOverdue(true)} className="py-2 text-xs text-brand">نمایش بقیه</button>
                  : overdueN > day.overdue.length && <Link href="/activities" className="block py-2 text-xs text-brand">بقیه در «فعالیت‌ها»</Link>}
              </div>
            </Part>}
            {day.no_next.length > 0 && <Part folded title="بی‌قدم بعدی" tip="معامله یا کارت بازی که هیچ فعالیتی برای آینده ندارد" n={day.no_next.length}>
              <ul className="divide-y divide-line text-sm" data-testid="myday-no-next">
                {day.no_next.map((it: any) => (
                  <li key={it.id} className="flex items-center gap-2 py-2">
                    <Link href={`/${it.kind === "deal" ? "deals" : "cases"}/${it.id}`} className="min-w-0 flex-1 truncate font-medium hover:text-brand">{it.title}</Link>
                    <span className="text-xs text-hint max-sm:hidden">{it.stage}</span>
                    <HealthIcons h={it.health} />
                    <Button size="sm" variant="outline" onClick={() => ui.openNew({ item: { id: it.id, title: it.title, kind: it.kind } })}><CalendarPlus size={14} aria-hidden /> برنامه</Button>
                  </li>))}
              </ul>
            </Part>}
            {day.unhealthy.length > 0 && <Part folded title="راکد و فاسد" tip="مدت زیادی در یک مرحله مانده یا فعالیتی نداشته" n={day.unhealthy.length}>
              <ul className="divide-y divide-line text-sm">{day.unhealthy.map((it: any) => <li key={it.id} className="flex items-center gap-2 py-2"><Link href={`/${it.kind === "deal" ? "deals" : "cases"}/${it.id}`} className="min-w-0 flex-1 truncate hover:text-brand">{it.title}</Link><HealthIcons h={it.health} /></li>)}</ul>
            </Part>}
          </Panel>
          {side && <div className="space-y-4">
            {(day.mentions.length > 0 || day.club_tasks.length > 0) && <Card title="برای شما">
              <ul className="space-y-2 text-sm">
                {day.mentions.map((m: any) => <li key={m.id} className="flex gap-2">{m.link ? <Link href={m.link} className="min-w-0 flex-1 truncate hover:text-brand">{m.title}</Link> : <span className="flex-1 truncate">{m.title}</span>}<span className="shrink-0 text-xs text-hint">{ago(m.created_at)}</span></li>)}
                {day.club_tasks.map((t: any) => <li key={t.person_id}><Link href={`/people/${t.person_id}`} className="hover:text-brand">{t.title}</Link></li>)}
              </ul>
            </Card>}
            {myGoals.length > 0 && <Card title={<Link href="/analytics/goals" className="hover:text-brand">اهداف من</Link>} tip="خط عمودی جایی است که امروز باید باشید">
                <ul className="space-y-3">
                  {myGoals.map((g: any) => (
                    <li key={g.id} className="text-sm">
                      <div className="mb-1 flex items-center gap-2"><span className="min-w-0 flex-1 truncate font-medium">{g.name}</span>
                        <span className="text-xs text-hint"><Num>{faDigits(g.achieved)}</Num> از <Num>{faDigits(g.target)}</Num></span></div>
                      <div className="relative h-2 rounded-full bg-ov">
                        <div className={cn("absolute inset-y-0 right-0 rounded-full", g.behind ? "bg-[var(--warn-fill)]" : "bg-accent")} style={{ width: `${Math.min((g.ratio ?? 0) * 100, 100)}%` }} />
                        <div className="absolute -inset-y-0.5 w-0.5 rounded bg-text" style={{ right: `${Math.min(g.elapsed_share * 100, 100)}%` }} title="جایی که امروز باید باشید" />
                      </div>
                    </li>))}
                </ul>
            </Card>}
          </div>}
        </div>
      )}
    </div>
  );
}

/** One list of the day. `folded`: only its name and size until it is opened, so the page never reads as one long to-do list. */
function Part({ title, n, tip, empty, testId, folded, children }: { title: string; n: number; tip?: string; empty?: string; testId?: string; folded?: boolean; children: React.ReactNode }) {
  const [open, setOpen] = useState(!folded);
  const name = <><Tip passive text={tip}>{title}</Tip> <span className="num ms-1 text-xs font-normal text-hint">{n > 0 ? faDigits(n) : empty}</span></>;
  return (
    <section className="px-4 py-3" data-testid={testId}>
      <h2 className="text-sm font-bold" data-testid={testId && "myday-tab-today"}>
        {folded ? <button type="button" aria-expanded={open} onClick={() => setOpen(!open)} className="flex w-full items-center text-start"><span className="flex-1">{name}</span><ChevronDown size={16} aria-hidden className={cn("text-hint transition", open && "rotate-180")} /></button> : name}
      </h2>
      {open && n > 0 && <div className="mt-1">{children}</div>}
    </section>
  );
}
