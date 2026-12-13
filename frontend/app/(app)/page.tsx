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
import { Button, Card, Empty } from "@/components/ui";
import { HealthIcons } from "@/components/pipelines/item-card";
import { ActivityLine, useActivityUI } from "@/components/activities/activity-ui";

export default function MyDay() {
  const me = useQuery<any>({ queryKey: ["me"], queryFn: () => api("/auth/me") });
  const d = useQuery<any>({ queryKey: ["my-day"], queryFn: () => api("/my-day"), refetchInterval: 60_000 });
  const ui = useActivityUI();
  const day = d.data;
  return (
    <div className="space-y-4">
      {ui.modals}
      <div className="flex flex-wrap items-center gap-2">
        <div>
          <h1 className="text-xl font-bold">کارهای امروز من</h1>
          <p className="text-sm text-stone-500">سلام {me.data?.full_name ?? ""} · {day?.date_text}</p>
        </div>
        <Button className="mr-auto" onClick={() => ui.openNew()}><Plus size={16} /> افزودن فعالیت</Button>
      </div>
      {!day ? <p className="text-sm text-stone-500">در حال بارگذاری…</p> : (
        <div className="grid gap-4 lg:grid-cols-[1fr_22rem]">
          <div className="space-y-4">
            {day.overdue.length > 0 && (
              <Card>
                <h2 className="mb-2 font-bold text-red-700" data-testid="myday-overdue">تاریخ گذشته ({faDigits(day.overdue_total ?? day.overdue.length)}){(day.overdue_total ?? 0) > day.overdue.length && <span className="mr-2 text-xs font-normal text-stone-500">{faDigits(day.overdue.length)} مورد قدیمی‌تر نمایش داده شده؛ بقیه در «فعالیت‌ها»</span>}</h2>
                <div className="space-y-2">{day.overdue.map((a: any) => <ActivityLine key={a.id} a={a} ui={ui} />)}</div>
              </Card>
            )}
            <Card>
              <h2 className="mb-2 font-bold" data-testid="myday-today">امروز ({faDigits(day.today.length)})</h2>
              {day.today.length === 0 ? <Empty title="برای امروز فعالیتی ندارید" /> : (
                <ol className="space-y-3">
                  {day.today_by_hour.map((g: any) => (
                    <li key={g.hour ?? "none"} className="flex gap-3">
                      <span className="w-14 shrink-0 pt-2 text-xs text-stone-500">{g.hour ? `${faDigits(g.hour)}:۰۰` : "بدون ساعت"}</span>
                      <div className="flex-1 space-y-2">{g.rows.map((a: any) => <ActivityLine key={a.id} a={a} ui={ui} showDate={false} />)}</div>
                    </li>
                  ))}
                </ol>
              )}
            </Card>
            <Card>
              <h2 className="mb-2 font-bold" data-testid="myday-no-next">موارد باز من بدون فعالیت بعدی ({faDigits(day.no_next.length)})</h2>
              {day.no_next.length === 0 ? <Empty title="همه موارد باز شما قدم بعدی دارند 👌" /> : (
                <ul className="divide-y text-sm">
                  {day.no_next.map((it: any) => (
                    <li key={it.id} className="flex items-center gap-2 py-2">
                      <Link href={`/${it.kind === "deal" ? "deals" : "cases"}/${it.id}`} className="flex-1 hover:text-brand">{it.title}</Link>
                      <span className="text-xs text-stone-500">{it.stage}</span>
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
              <h2 className="mb-2 font-bold">راکد و فاسد</h2>
              {day.unhealthy.length === 0 ? <p className="text-sm text-stone-500">موردی نیست.</p> : (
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
              {day.mentions.length === 0 ? <p className="text-sm text-stone-500">پیامی نیست.</p> : (
                <ul className="space-y-1 text-sm">{day.mentions.map((m: any) => <li key={m.id}>{m.link ? <Link href={m.link} className="hover:text-brand">{m.title}</Link> : m.title} <span className="text-xs text-stone-400">{ago(m.created_at)}</span></li>)}</ul>
              )}
            </Card>
            <Card>
              <h2 className="mb-2 flex items-center gap-1 font-bold"><Gift size={16} /> کارهای باشگاه</h2>
              {day.club_tasks.length === 0 ? <p className="text-sm text-stone-500">امروز تولد مشتری VIP شما نیست.</p> : (
                <ul className="space-y-1 text-sm">{day.club_tasks.map((t: any) => <li key={t.person_id}><Link href={`/people/${t.person_id}`} className="hover:text-brand">🎂 {t.title}</Link></li>)}</ul>
              )}
            </Card>
            <Card>
              <h2 className="mb-1 flex items-center gap-1 font-bold"><Target size={16} /> پیشرفت اهداف</h2>
              <p className="text-sm text-stone-500">اهداف فروش با بخش گزارش‌ها و اهداف (بخش ۱۱) اینجا نمایش داده می‌شوند.</p>
            </Card>
          </div>
        </div>
      )}
    </div>
  );
}
