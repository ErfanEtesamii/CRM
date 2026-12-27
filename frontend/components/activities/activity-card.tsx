"use client";
// Didar-style activity card for the deal / person / company pages: owner avatar on a dashed rail, the
// description under its own label, a meta line and, once done, the result in a highlighted box.
import dayjs from "dayjs";
import { AlignRight, Building2, Check, ClipboardCheck, MessageSquare, Smile } from "lucide-react";
import Link from "next/link";
import { faDigits } from "@/lib/fa";
import { MONTHS, TZ, WEEKDAYS } from "@/lib/jalali";
import { jParts, useActivityTypes, weekdayIdx, type Activity } from "@/lib/activities";
import { Avatar, cn, Select } from "@/components/ui";
import type { ActivityUI } from "./activity-ui";
import TypeIcon from "./type-icon";

/** «یکشنبه ۶ دی ۱۴۰۵، ساعت ۱۳:۳۶» */
export function longDate(isoDay: string, time?: string | null) {
  const { y, m, d } = jParts(isoDay);
  return `${WEEKDAYS[weekdayIdx(isoDay)]} ${faDigits(d)} ${MONTHS[m - 1]} ${faDigits(y)}${time ? `، ساعت ${faDigits(time)}` : ""}`;
}

export function longDateTime(iso: string) {
  const t = dayjs(iso).tz(TZ);
  return longDate(t.format("YYYY-MM-DD"), t.format("HH:mm"));
}

export function SectionPill({ children, testId }: { children: React.ReactNode; testId?: string }) {
  return <p className="flex justify-center"><span data-testid={testId} className="rounded-lg bg-ov12 px-5 py-1.5 text-sm font-bold">{children}</span></p>;
}

export default function ActivityCard({ a, ui, testId = "activity-line" }: { a: Activity; ui: ActivityUI; testId?: string }) {
  const types = useActivityTypes();
  const open = () => ui.openDetail(a.id);
  // imported records may carry their text in the title only
  const text = a.description || (a.title !== a.type?.name ? a.title : "");
  const heading = a.type?.name ?? a.title;
  return (
    <div className="flex items-stretch gap-3 text-sm" data-testid={testId} data-id={a.id}>
      <div className="flex w-12 shrink-0 flex-col items-center" aria-hidden>
        <span className="relative">
          <Avatar name={a.owner.name} id={a.owner.id} size={44} />
          <span className="absolute -left-1 -top-1 flex h-5 w-5 items-center justify-center rounded-full border border-line bg-card"><TypeIcon icon={a.type?.icon} color={a.type?.color} size={11} /></span>
        </span>
        <span className="mt-1 flex-1 border-r border-dashed border-line" />
      </div>
      <article className={cn("min-w-0 flex-1 overflow-hidden rounded-xl border border-ov12 border-s-4 bg-card shadow-md",
        a.done ? "border-s-success" : a.overdue ? "border-s-danger" : "border-s-brand")}>
        <div className={cn("flex items-center gap-2 border-b border-ov12 px-3 py-2", a.done ? "bg-success-soft" : a.overdue ? "bg-danger-soft" : "bg-brand-soft")}>
            <button type="button" role="checkbox" aria-checked={a.done} aria-label={`انجام ${a.title}`} disabled={a.done || !a.can_edit} onClick={open}
              className={cn("flex h-6 w-6 shrink-0 items-center justify-center rounded-full border-2 border-success", a.done && "bg-success-soft text-success")}>
              {a.done && <Check size={14} />}
            </button>
            <button type="button" onClick={open} className="text-right text-base font-bold hover:text-brand">{heading}</button>
        </div>
        {text && (
            <button type="button" onClick={open} className="m-3 flex w-[calc(100%-1.5rem)] items-start gap-3 rounded-lg border border-ov12 bg-ov4 p-3 text-right">
              <span className="flex shrink-0 items-center gap-1 rounded bg-warning-soft px-2 py-1 text-xs text-hint"><AlignRight size={12} /> توضیحات فعالیت</span>
              <span className="min-w-0 flex-1 whitespace-pre-wrap leading-7">{text}</span>
            </button>
        )}
        <p className={cn("flex flex-wrap items-center gap-x-4 gap-y-1 bg-ov4 px-3 py-2 text-xs text-hint", !text && "border-t-0")}>
            <span className={cn(a.overdue ? "font-bold text-danger" : !a.done && "text-success")}>
              {a.created_by_name ? `ایجاد شده توسط ${a.created_by_name}` : `مسئول: ${a.owner.name}`} - زمان برنامه‌ریزی شده: {longDate(a.due_date, a.due_time)}
            </span>
            {a.person && <Link href={`/people/${a.person.id}`} className="flex items-center gap-1 hover:text-brand"><Smile size={13} />{a.person.name}</Link>}
            {a.company && <Link href={`/companies/${a.company.id}`} className="flex items-center gap-1 hover:text-brand"><Building2 size={13} />{a.company.name}</Link>}
            {a.comments > 0 && <span className="flex items-center gap-1"><MessageSquare size={13} />{faDigits(a.comments)}</span>}
            {!a.done && a.can_edit && (
              <Select aria-label="تعویق" value="" className="py-0.5 text-xs" onChange={(e) => e.target.value && ui.act(`/activities/${a.id}/postpone`, { amount: e.target.value })}>
                <option value="">تعویق…</option>
                {Object.entries(types.data?.postpone ?? {}).map(([k, l]) => <option key={k} value={k}>{l}</option>)}
              </Select>
            )}
        </p>
        {a.done && (
          <div className="border-t border-ov12 bg-warning-soft p-3">
            {a.result && <p className="flex items-start gap-2 whitespace-pre-wrap leading-7"><ClipboardCheck size={16} className="mt-1 shrink-0 text-hint" />{a.result}</p>}
            {a.done_at && <p className="mt-1 text-xs text-hint">{longDateTime(a.done_at)}، انجام شده توسط {a.done_by_name ?? a.owner.name}</p>}
          </div>
        )}
      </article>
    </div>
  );
}
