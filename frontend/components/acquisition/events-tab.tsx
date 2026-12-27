"use client";
// Exhibitions and events (Didar «لیدا»): fast lead capture at a booth, plus a QR visitors scan to register themselves.
import { useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CalendarRange, Flame, MapPin, Pencil, Plus, Smartphone, Store, Users } from "lucide-react";
import { api } from "@/lib/api";
import { faDigits } from "@/lib/fa";
import { jDate, jDateTime } from "@/lib/jalali";
import { useUsers } from "@/lib/pipelines";
import { Badge, Button, Card, Drawer, Empty, Field, Input, JalaliDateInput, ListSkeleton, Modal, Num, Select, Switch, useToast } from "@/components/ui";
import { LinkRow, QrBox, RATING } from "./shared";

const blank = () => ({ name: "", slug: "", place: "", starts_on: "", ends_on: "", pipeline_id: "", stage_id: "", owner_id: "", group_id: "", tags: [], interests: [] as string[], public_enabled: true, welcome_sms: "", club_join: false, active: true });

export default function EventsTab() {
  const ev = useQuery<any[]>({ queryKey: ["capture-events"], queryFn: () => api("/acquisition/events") });
  const me = useQuery<any>({ queryKey: ["me"], queryFn: () => api("/auth/me") });
  const canManage = (me.data?.permissions ?? []).includes("acquisition.manage");
  const [edit, setEdit] = useState<any>(null);
  const [leads, setLeads] = useState<any>(null);
  if (ev.isLoading) return <Card><ListSkeleton rows={4} /></Card>;
  return (
    <div className="space-y-3">
      {(ev.data?.length ?? 0) > 0 && <div className="flex flex-wrap items-center gap-2">
        <span className="text-sm text-hint"><Num>{faDigits(ev.data!.filter((e) => e.active).length)}</Num> رویداد فعال <span className="mx-1">|</span> <Num>{faDigits(ev.data!.reduce((a, e) => a + (e.leads || 0), 0))}</Num> سرنخ</span>
        <span className="flex-1" />
        {canManage && <Button onClick={() => setEdit(blank())}><Plus size={16} aria-hidden /> رویداد جدید</Button>}
      </div>}
      {!ev.data?.length ? (
        <Card tone="flat"><Empty icon={<Store size={22} />} title="هنوز رویدادی ثبت نشده"
          hint="برای هر نمایشگاه یک رویداد بسازید؛ همکاران در غرفه با موبایل سرنخ ثبت می‌کنند و بازدیدکننده‌ها با اسکن QR خودشان ثبت‌نام می‌کنند."
          action={canManage ? <Button onClick={() => setEdit(blank())}>ساخت اولین رویداد</Button> : undefined} /></Card>
      ) : (
        <div className="grid gap-3 lg:grid-cols-2">
          {ev.data.map((e) => (
            <section key={e.id} className="flex gap-4 rounded-2xl border border-line bg-card p-4 shadow-sm">
              {e.public_enabled && e.active ? <QrBox text={e.public_link} name={`event-${e.slug}`} size={104} /> :
                <div className="flex h-[116px] w-[116px] shrink-0 items-center justify-center rounded-xl bg-ov text-center text-xs text-hint">{e.active ? "QR خاموش" : "بسته‌شده"}</div>}
              <div className="min-w-0 flex-1 space-y-2">
                <div className="flex items-start gap-2">
                  <div className="min-w-0 flex-1"><h3 className="truncate font-extrabold">{e.name}</h3>
                    <div className="flex flex-wrap gap-x-3 text-xs text-hint">
                      {e.place && <span className="inline-flex items-center gap-1"><MapPin size={12} aria-hidden />{e.place}</span>}
                      {e.starts_on && <span className="inline-flex items-center gap-1"><CalendarRange size={12} aria-hidden /><Num>{jDate(e.starts_on)}</Num>{e.ends_on && <> تا <Num>{jDate(e.ends_on)}</Num></>}</span>}
                    </div></div>
                  {!e.active && <Badge>بسته</Badge>}
                  {canManage && <button aria-label="ویرایش" onClick={() => setEdit({ ...blank(), ...e, starts_on: e.starts_on ?? "", ends_on: e.ends_on ?? "", pipeline_id: e.pipeline_id ?? "", stage_id: e.stage_id ?? "", owner_id: e.owner_id ?? "", group_id: e.group_id ?? "", place: e.place ?? "", welcome_sms: e.welcome_sms ?? "" })} className="flex h-8 w-8 items-center justify-center rounded-md text-hint hover:bg-ov hover:text-text"><Pencil size={15} /></button>}
                </div>
                <div className="grid grid-cols-3 gap-2">
                  <Stat icon={Users} label="سرنخ" value={e.leads} />
                  <Stat icon={Flame} label="داغ" value={e.hot} tone="text-danger" />
                  <Stat icon={CalendarRange} label="امروز" value={e.today} tone="text-success" />
                </div>
                {e.public_enabled && <LinkRow url={e.public_link} />}
                <div className="flex flex-wrap gap-2">
                  {e.active && <Link href={`/acquisition/capture/${e.id}`}><Button size="sm"><Smartphone size={15} aria-hidden /> ثبت سرنخ</Button></Link>}
                  <Button size="sm" variant="outline" onClick={() => setLeads(e)}>سرنخ‌ها</Button>
                </div>
              </div>
            </section>
          ))}
        </div>
      )}
      {edit && <EventEditor value={edit} onClose={() => setEdit(null)} />}
      <LeadsDrawer ev={leads} onClose={() => setLeads(null)} />
    </div>
  );
}

function Stat({ icon: Icon, label, value, tone = "text-brand" }: { icon: any; label: string; value: number; tone?: string }) {
  return (
    <div className="rounded-xl bg-ov px-2 py-1.5 text-center">
      <div className={`num text-lg font-extrabold leading-tight ${value ? tone : "text-hint"}`}>{faDigits(value ?? 0)}</div>
      <div className="flex items-center justify-center gap-1 text-[10.5px] text-hint"><Icon size={11} aria-hidden />{label}</div>
    </div>
  );
}

function LeadsDrawer({ ev, onClose }: { ev: any; onClose: () => void }) {
  const q = useQuery<any[]>({ queryKey: ["capture-leads", ev?.id], queryFn: () => api(`/acquisition/events/${ev.id}/leads`), enabled: !!ev });
  return (
    <Drawer open={!!ev} onClose={onClose} title={ev ? `سرنخ‌های ${ev.name}` : ""} side="left">
      <div className="p-3">
        {q.isLoading ? <ListSkeleton rows={5} /> : !q.data?.length ? <p className="py-8 text-center text-sm text-hint">هنوز سرنخی ثبت نشده است.</p> : (
          <ul className="space-y-2">{q.data.map((l) => (
            <li key={l.id} className="rounded-xl border border-line p-2.5">
              <div className="flex items-center gap-2">
                <Link href={l.item_id ? `/cases/${l.item_id}` : `/people/${l.person_id}`} className="min-w-0 flex-1 truncate text-sm font-bold hover:text-brand">{l.name || "بدون نام"}</Link>
                <Badge tone={RATING[l.rating]?.tone ?? "neutral"} dot>{RATING[l.rating]?.label ?? l.rating}</Badge>
              </div>
              <div className="mt-0.5 flex flex-wrap gap-x-2 text-[11px] text-hint"><Num>{jDateTime(l.created_at)}</Num><span>{l.by}</span>{l.interests?.length > 0 && <span>{l.interests.join("، ")}</span>}</div>
              {l.note && <p className="mt-1 text-xs">{l.note}</p>}
            </li>))}
          </ul>
        )}
      </div>
    </Drawer>
  );
}

function EventEditor({ value, onClose }: { value: any; onClose: () => void }) {
  const qc = useQueryClient(); const toast = useToast();
  const [v, setV] = useState<any>(value);
  const [err, setErr] = useState<string | null>(null);
  const [tag, setTag] = useState("");
  const set = (k: string, x: any) => setV((o: any) => ({ ...o, [k]: x }));
  const pls = useQuery<any>({ queryKey: ["pipelines", "case"], queryFn: () => api("/pipelines?kind=case") });
  const groups = useQuery<any[]>({ queryKey: ["contact-groups", "person"], queryFn: () => api("/contact-groups?entity=person") });
  const users = useUsers();
  const stages = (pls.data?.items ?? []).find((p: any) => p.id === v.pipeline_id)?.stages ?? [];
  const save = useMutation({
    mutationFn: () => {
      const body = { ...v, starts_on: v.starts_on || null, ends_on: v.ends_on || null, pipeline_id: v.pipeline_id || null, stage_id: v.stage_id || null,
        owner_id: v.owner_id || null, group_id: v.group_id || null, place: v.place || null, welcome_sms: v.welcome_sms || null };
      return v.id ? api(`/acquisition/events/${v.id}`, { method: "PUT", json: body }) : api("/acquisition/events", { method: "POST", json: body });
    },
    onSuccess: () => { toast.success("رویداد ذخیره شد"); qc.invalidateQueries({ queryKey: ["capture-events"] }); qc.invalidateQueries({ queryKey: ["acq-overview"] }); onClose(); },
    onError: (e: any) => setErr(e.message),
  });
  const addTag = () => { const t = tag.trim(); if (t && !v.interests.includes(t)) set("interests", [...v.interests, t]); setTag(""); };
  return (
    <Modal open onClose={onClose} title={v.id ? "ویرایش رویداد" : "رویداد جدید"} size="lg">
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="نام رویداد">{(p) => <Input {...p} value={v.name} onChange={(e) => set("name", e.target.value)} placeholder="نمایشگاه صنایع دستی تهران" />}</Field>
        <Field label="نشانی QR" hint="حروف انگلیسی، عدد و خط تیره">{(p) => <Input {...p} dir="ltr" value={v.slug} onChange={(e) => set("slug", e.target.value.toLowerCase())} placeholder="expo-tehran" />}</Field>
        <Field label="محل">{(p) => <Input {...p} value={v.place} onChange={(e) => set("place", e.target.value)} />}</Field>
        <div className="grid grid-cols-2 gap-2">
          <Field label="شروع">{() => <JalaliDateInput value={v.starts_on} onChange={(x) => set("starts_on", x)} clearable ariaLabel="شروع" />}</Field>
          <Field label="پایان">{() => <JalaliDateInput value={v.ends_on} onChange={(x) => set("ends_on", x)} clearable ariaLabel="پایان" />}</Field>
        </div>
        <Field label="کاریز کارت مقصد" hint="خالی = فقط شخص ساخته می‌شود">{(p) => <Select {...p} className="w-full" value={v.pipeline_id} onChange={(e) => setV({ ...v, pipeline_id: e.target.value, stage_id: "" })}><option value="">بدون کارت</option>{(pls.data?.items ?? []).map((x: any) => <option key={x.id} value={x.id}>{x.name}</option>)}</Select>}</Field>
        <Field label="مرحله">{(p) => <Select {...p} className="w-full" value={v.stage_id} disabled={!v.pipeline_id} onChange={(e) => set("stage_id", e.target.value)}><option value="">مرحله اول</option>{stages.map((s: any) => <option key={s.id} value={s.id}>{s.name}</option>)}</Select>}</Field>
        <Field label="مسئول سرنخ‌ها" hint="خالی = همکاری که سرنخ را ثبت می‌کند">{(p) => <Select {...p} className="w-full" value={v.owner_id} onChange={(e) => set("owner_id", e.target.value)}><option value="">ثبت‌کننده</option>{(users.data ?? []).filter((u: any) => !u.deleted_at || u.id === v.owner_id).map((u: any) => <option key={u.id} value={u.id}>{u.full_name}</option>)}</Select>}</Field>
        <Field label="گروه اشخاص">{(p) => <Select {...p} className="w-full" value={v.group_id} onChange={(e) => set("group_id", e.target.value)}><option value="">بدون گروه</option>{(groups.data ?? []).map((g: any) => <option key={g.id} value={g.id}>{g.name}</option>)}</Select>}</Field>
        <div className="sm:col-span-2">
          <div className="mb-1 text-sm font-medium text-hint">گزینه‌های علاقه‌مندی</div>
          <div className="flex flex-wrap items-center gap-1.5 rounded-xl border border-line p-2">
            {v.interests.map((t: string) => <button key={t} type="button" onClick={() => set("interests", v.interests.filter((x: string) => x !== t))} className="rounded-full bg-brand-soft px-2.5 py-0.5 text-xs text-brand hover:bg-danger-soft hover:text-danger" title="حذف">{t} ✕</button>)}
            <input value={tag} onChange={(e) => setTag(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter" || e.key === "،" || e.key === ",") { e.preventDefault(); addTag(); } }} onBlur={addTag}
              placeholder="مثلاً خاتم‌کاری + Enter" className="min-w-32 flex-1 bg-transparent px-1 text-sm outline-none" />
          </div>
        </div>
        <Field label="پیامک خوش‌آمد" hint="{name} و {event} جایگزین می‌شوند؛ خالی = بدون پیامک" className="sm:col-span-2">{(p) => <Input {...p} value={v.welcome_sms} onChange={(e) => set("welcome_sms", e.target.value)} />}</Field>
        <div className="flex flex-wrap gap-x-6 gap-y-2 text-sm sm:col-span-2">
          <label className="flex items-center gap-2"><Switch checked={v.public_enabled} onChange={(x) => set("public_enabled", x)} label="ثبت‌نام با QR" /> ثبت‌نام بازدیدکننده با QR</label>
          <label className="flex items-center gap-2"><Switch checked={v.club_join} onChange={(x) => set("club_join", x)} label="عضویت باشگاه" /> عضویت در باشگاه</label>
          <label className="flex items-center gap-2"><Switch checked={v.active} onChange={(x) => set("active", x)} label="فعال" /> فعال</label>
        </div>
      </div>
      {err && <p role="alert" className="mt-3 text-sm text-danger">{err}</p>}
      <div className="mt-4 flex justify-end gap-2"><Button variant="ghost" onClick={onClose}>انصراف</Button><Button loading={save.isPending} onClick={() => save.mutate()}>ذخیره</Button></div>
    </Modal>
  );
}
