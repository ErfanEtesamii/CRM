"use client";
// Booking links (Didar «رزرواسیون»): each user has a public page where customers pick a free slot of their calendar.
import { useEffect, useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CalendarClock, CalendarX2, Clock, MapPin, Pencil, Plus, User } from "lucide-react";
import { api } from "@/lib/api";
import { faDigits } from "@/lib/fa";
import { jDate } from "@/lib/jalali";
import { useActivityTypes } from "@/lib/activities";
import { useUsers } from "@/lib/pipelines";
import { Badge, Button, Card, ConfirmDialog, Empty, Field, Input, ListSkeleton, Modal, Num, Select, Switch, Textarea, useToast } from "@/components/ui";
import { LinkRow, QrBox, WeeklyHours } from "./shared";

const DEFAULT_WEEK = { "5": [["09:00", "13:00"], ["14:00", "17:00"]], "6": [["09:00", "13:00"], ["14:00", "17:00"]], "0": [["09:00", "13:00"], ["14:00", "17:00"]], "1": [["09:00", "13:00"], ["14:00", "17:00"]], "2": [["09:00", "13:00"], ["14:00", "17:00"]], "3": [["09:00", "13:00"]], "4": [] };
const blank = (slug = "") => ({ slug, title: "جلسه مشاوره", intro: "", duration_min: 30, buffer_min: 0, horizon_days: 14, min_notice_hours: 2, weekly: DEFAULT_WEEK, location: "", activity_type_id: "", confirmation_sms: "{name} عزیز، جلسه شما {date} ساعت {time} ثبت شد.", active: true });
const tehranTime = (iso: string) => new Intl.DateTimeFormat("fa-IR", { timeZone: "Asia/Tehran", hour: "2-digit", minute: "2-digit", hour12: false }).format(new Date(iso));
const weekday = (iso: string) => new Intl.DateTimeFormat("fa-IR", { timeZone: "Asia/Tehran", weekday: "long" }).format(new Date(iso));

export default function BookingTab() {
  const qc = useQueryClient(); const toast = useToast();
  const me = useQuery<any>({ queryKey: ["me"], queryFn: () => api("/auth/me") });
  const pages = useQuery<any[]>({ queryKey: ["booking-pages"], queryFn: () => api("/acquisition/booking-pages") });
  const books = useQuery<any[]>({ queryKey: ["bookings"], queryFn: () => api("/acquisition/bookings") });
  const users = useUsers();
  const [edit, setEdit] = useState<any>(null);
  const [cancel, setCancel] = useState<any>(null);
  const mine = (pages.data ?? []).find((p) => p.user_id === me.data?.id);
  const others = (pages.data ?? []).filter((p) => p.user_id !== me.data?.id);
  const uname = (id: string) => users.data?.find((u: any) => u.id === id)?.full_name ?? "";
  const doCancel = useMutation({
    mutationFn: (id: string) => api(`/acquisition/bookings/${id}/cancel`, { method: "POST" }),
    onSuccess: () => { setCancel(null); toast.success("رزرو لغو شد"); qc.invalidateQueries({ queryKey: ["bookings"] }); qc.invalidateQueries({ queryKey: ["acq-overview"] }); },
    onError: (e: any) => toast.error(e.message),
  });
  if (pages.isLoading || me.isLoading) return <Card><ListSkeleton rows={4} /></Card>;
  const suggested = (me.data?.email ?? "").split("@")[0].toLowerCase().replace(/[^a-z0-9-]/g, "") || "me";

  return (
    <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_380px]">
      <div className="space-y-4">
        {mine ? (
          <Card className="overflow-hidden">
            <div className="flex flex-wrap items-start gap-4">
              <QrBox text={mine.link} name={`booking-${mine.slug}`} size={112} />
              <div className="min-w-0 flex-1 space-y-2">
                <div className="flex flex-wrap items-center gap-2"><h2 className="text-lg font-extrabold">{mine.title}</h2>
                  <Badge tone={mine.active ? "success" : "neutral"} dot>{mine.active ? "فعال" : "غیرفعال"}</Badge></div>
                <LinkRow url={mine.link} />
                <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-hint">
                  <span className="inline-flex items-center gap-1"><Clock size={13} aria-hidden /> <Num>{faDigits(mine.duration_min)}</Num> دقیقه</span>
                  {mine.location && <span className="inline-flex items-center gap-1"><MapPin size={13} aria-hidden /> {mine.location}</span>}
                  <span>تا <Num>{faDigits(mine.horizon_days)}</Num> روز آینده</span>
                </div>
                <div className="flex flex-wrap gap-2 pt-1">
                  <Badge tone="brand">این ماه <Num>{faDigits(mine.month)}</Num></Badge><Badge tone="success">پیش‌رو <Num>{faDigits(mine.upcoming)}</Num></Badge>
                </div>
              </div>
              <Button variant="outline" onClick={() => setEdit({ ...mine, activity_type_id: mine.activity_type_id ?? "", intro: mine.intro ?? "", location: mine.location ?? "", confirmation_sms: mine.confirmation_sms ?? "" })}><Pencil size={15} aria-hidden /> ویرایش</Button>
            </div>
          </Card>
        ) : (
          <Card tone="flat"><Empty icon={<CalendarClock size={22} />} title="هنوز لینک رزرو ندارید"
            hint="ساعت‌های آزادتان را تعیین کنید؛ لینک یا QR را برای مشتری بفرستید تا خودش زمان جلسه را انتخاب کند."
            action={<Button onClick={() => setEdit(blank(suggested))}><Plus size={16} aria-hidden /> ساخت لینک رزرو</Button>} /></Card>
        )}

        {others.length > 0 && (
          <Card title="لینک‌های همکاران">
            <div className="divide-y divide-line">
              {others.map((p) => (
                <div key={p.id} className="flex flex-wrap items-center gap-3 py-2">
                  <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-ov text-hint" aria-hidden><User size={15} /></span>
                  <div className="min-w-0 flex-1"><b className="text-sm">{uname(p.user_id)}</b><span className="mx-2 text-xs text-hint">{p.title}</span></div>
                  <LinkRow url={p.link} className="w-56 max-sm:w-full" />
                  <Badge tone="brand"><Num>{faDigits(p.month)}</Num> این ماه</Badge>
                  <Button size="sm" variant="ghost" onClick={() => setEdit({ ...p, activity_type_id: p.activity_type_id ?? "", intro: p.intro ?? "", location: p.location ?? "", confirmation_sms: p.confirmation_sms ?? "" })}>ویرایش</Button>
                </div>
              ))}
            </div>
          </Card>
        )}
      </div>

      <Card title="جلسه‌های پیش‌رو" action={books.data ? <Badge tone="brand"><Num>{faDigits(books.data.length)}</Num></Badge> : undefined}>
        {books.isLoading ? <ListSkeleton rows={3} /> : !books.data?.length ? <p className="py-6 text-center text-sm text-hint">رزرو پیش‌رویی نیست.</p> : (
          <ul className="space-y-2">
            {books.data.map((b) => (
              <li key={b.id} className="flex items-center gap-3 rounded-xl border border-line p-2.5">
                <div className="flex w-14 shrink-0 flex-col items-center rounded-lg bg-brand-soft py-1 text-brand">
                  <span className="text-[10px]">{weekday(b.start_at)}</span><span className="num text-sm font-extrabold">{tehranTime(b.start_at)}</span>
                </div>
                <div className="min-w-0 flex-1 leading-tight">
                  {b.person_id ? <Link href={`/people/${b.person_id}`} className="text-sm font-bold hover:text-brand">{b.name}</Link> : <b className="text-sm">{b.name}</b>}
                  <div className="text-[11px] text-hint"><Num>{jDate(b.start_at)}</Num> <span className="mx-1">|</span> <bdi dir="ltr">{faDigits(b.mobile)}</bdi></div>
                  {b.note && <div className="truncate text-[11px] text-hint">{b.note}</div>}
                </div>
                <button aria-label="لغو رزرو" title="لغو رزرو" onClick={() => setCancel(b)} className="flex h-8 w-8 items-center justify-center rounded-md text-hint hover:bg-danger-soft hover:text-danger"><CalendarX2 size={16} /></button>
              </li>
            ))}
          </ul>
        )}
      </Card>

      {edit && <PageEditor value={edit} onClose={() => setEdit(null)} />}
      <ConfirmDialog open={!!cancel} onClose={() => setCancel(null)} danger busy={doCancel.isPending} confirmLabel="لغو رزرو"
        title="لغو این رزرو؟" message={cancel ? `جلسه‌ی ${cancel.name} لغو و از تقویم حذف می‌شود. به مشتری خبر بدهید.` : ""} onConfirm={() => doCancel.mutate(cancel.id)} />
    </div>
  );
}

function PageEditor({ value, onClose }: { value: any; onClose: () => void }) {
  const qc = useQueryClient(); const toast = useToast();
  const [v, setV] = useState<any>(value);
  const [err, setErr] = useState<string | null>(null);
  const types = useActivityTypes();
  useEffect(() => setV(value), [value]);
  const set = (k: string, x: any) => setV((o: any) => ({ ...o, [k]: x }));
  const save = useMutation({
    mutationFn: () => {
      const body = { ...v, activity_type_id: v.activity_type_id || null, intro: v.intro || null, location: v.location || null, confirmation_sms: v.confirmation_sms || null };
      return v.id ? api(`/acquisition/booking-pages/${v.id}`, { method: "PUT", json: body }) : api("/acquisition/booking-pages", { method: "POST", json: body });
    },
    onSuccess: () => { toast.success("لینک رزرو ذخیره شد"); qc.invalidateQueries({ queryKey: ["booking-pages"] }); qc.invalidateQueries({ queryKey: ["acq-overview"] }); onClose(); },
    onError: (e: any) => setErr(e.message),
  });
  return (
    <Modal open onClose={onClose} title={v.id ? "ویرایش لینک رزرو" : "لینک رزرو جدید"} size="lg">
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="عنوان">{(p) => <Input {...p} value={v.title} onChange={(e) => set("title", e.target.value)} />}</Field>
        <Field label="نشانی" hint="فقط حروف انگلیسی، عدد و خط تیره">{(p) => <Input {...p} dir="ltr" value={v.slug} onChange={(e) => set("slug", e.target.value.toLowerCase())} />}</Field>
        <div className="grid grid-cols-2 gap-3 sm:col-span-2 sm:grid-cols-4">
          <Field label="مدت (دقیقه)">{(p) => <Input {...p} type="number" min={10} value={v.duration_min} onChange={(e) => set("duration_min", Number(e.target.value))} />}</Field>
          <Field label="فاصله بین جلسه">{(p) => <Input {...p} type="number" min={0} value={v.buffer_min} onChange={(e) => set("buffer_min", Number(e.target.value))} />}</Field>
          <Field label="تا چند روز">{(p) => <Input {...p} type="number" min={1} max={60} value={v.horizon_days} onChange={(e) => set("horizon_days", Number(e.target.value))} />}</Field>
          <Field label="حداقل ساعت قبل">{(p) => <Input {...p} type="number" min={0} value={v.min_notice_hours} onChange={(e) => set("min_notice_hours", Number(e.target.value))} />}</Field>
        </div>
        <Field label="محل یا لینک جلسه">{(p) => <Input {...p} value={v.location} onChange={(e) => set("location", e.target.value)} />}</Field>
        <Field label="نوع فعالیت">{(p) => <Select {...p} className="w-full" value={v.activity_type_id} onChange={(e) => set("activity_type_id", e.target.value)}><option value="">جلسه (خودکار)</option>{(types.data?.types ?? []).map((t: any) => <option key={t.id} value={t.id}>{t.name}</option>)}</Select>}</Field>
        <Field label="توضیح برای مشتری" className="sm:col-span-2">{(p) => <Textarea {...p} rows={2} value={v.intro} onChange={(e) => set("intro", e.target.value)} />}</Field>
        <Field label="پیامک تأیید" hint="{name}، {date}، {time} و {title} جایگزین می‌شوند؛ خالی = بدون پیامک" className="sm:col-span-2">{(p) => <Input {...p} value={v.confirmation_sms} onChange={(e) => set("confirmation_sms", e.target.value)} />}</Field>
        <div className="sm:col-span-2"><div className="mb-1 text-sm font-medium text-hint">ساعت‌های آزاد</div><WeeklyHours value={v.weekly} onChange={(w) => set("weekly", w)} /></div>
        <label className="flex items-center gap-2 text-sm sm:col-span-2"><Switch checked={v.active} onChange={(x) => set("active", x)} label="فعال" /> فعال</label>
      </div>
      {err && <p role="alert" className="mt-3 text-sm text-danger">{err}</p>}
      <div className="mt-4 flex justify-end gap-2"><Button variant="ghost" onClick={onClose}>انصراف</Button><Button loading={save.isPending} onClick={() => save.mutate()}>ذخیره</Button></div>
    </Modal>
  );
}
