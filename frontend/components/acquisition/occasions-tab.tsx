"use client";
// B2B gift occasions: before Nowruz, Yalda, employee day…, every corporate contact in the chosen groups gets a follow-up
// activity for its owner, once per year. The list is ordered by how soon each occasion comes.
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CalendarHeart, Pencil, Play, Plus, Sparkles, Trash2 } from "lucide-react";
import { api } from "@/lib/api";
import { faDigits } from "@/lib/fa";
import { MONTHS } from "@/lib/jalali";
import { useActivityTypes } from "@/lib/activities";
import { useUsers } from "@/lib/pipelines";
import { Badge, Button, Card, ConfirmDialog, Empty, Field, Input, ListSkeleton, Modal, Num, Progress, Select, Switch, cn, useToast } from "@/components/ui";

const blank = () => ({ name: "", jmonth: 1, jday: 1, lead_days: 21, entity: "company", group_ids: [] as string[], activity_type_id: "", title: "پیگیری هدیه {occasion} برای {name}", fallback_owner_id: "", active: true });

export default function OccasionsTab() {
  const qc = useQueryClient(); const toast = useToast();
  const q = useQuery<any[]>({ queryKey: ["occasions"], queryFn: () => api("/acquisition/occasions") });
  const me = useQuery<any>({ queryKey: ["me"], queryFn: () => api("/auth/me") });
  const canManage = (me.data?.permissions ?? []).includes("acquisition.manage");
  const [edit, setEdit] = useState<any>(null);
  const [del, setDel] = useState<any>(null);
  const inv = () => { qc.invalidateQueries({ queryKey: ["occasions"] }); qc.invalidateQueries({ queryKey: ["acq-overview"] }); };
  const defaults = useMutation({ mutationFn: () => api("/acquisition/occasions/defaults", { method: "POST" }), onSuccess: (r: any) => { toast.success(`${faDigits(r.added)} مناسبت افزوده شد`); inv(); } });
  const run = useMutation({ mutationFn: (id: string) => api(`/acquisition/occasions/${id}/run`, { method: "POST" }), onSuccess: (r: any) => { if (r.created) toast.success(`${faDigits(r.created)} پیگیری ساخته شد`); else toast.info("همه‌ی پیگیری‌ها از قبل ساخته شده‌اند"); inv(); }, onError: (e: any) => toast.error(e.message) });
  const remove = useMutation({ mutationFn: (id: string) => api(`/acquisition/occasions/${id}`, { method: "DELETE" }), onSuccess: () => { setDel(null); toast.success("مناسبت حذف شد"); inv(); } });
  const toggle = useMutation({ mutationFn: (o: any) => api(`/acquisition/occasions/${o.id}`, { method: "PUT", json: { ...strip(o), active: !o.active } }), onSuccess: inv });
  if (q.isLoading) return <Card><ListSkeleton rows={4} /></Card>;
  const rows = q.data ?? [];
  return (
    <div className="space-y-3">
      {canManage && rows.length > 0 && <div className="flex flex-wrap items-center gap-2">
        <span className="text-sm text-hint">نزدیک‌ترین: <b className="text-text">{rows[0].name}</b> (<Num>{faDigits(rows[0].days_left)}</Num> روز دیگر)</span><span className="flex-1" />
        <Button variant="outline" loading={defaults.isPending} onClick={() => defaults.mutate()}><Sparkles size={15} aria-hidden /> مناسبت‌های رایج</Button>
        <Button onClick={() => setEdit(blank())}><Plus size={16} aria-hidden /> مناسبت جدید</Button>
      </div>}
      {!rows.length ? (
        <Card tone="flat"><Empty icon={<CalendarHeart size={22} />} title="هنوز مناسبتی تعریف نشده"
          hint="نوروز، یلدا، روز کارمند…؛ چند روز قبل از هر مناسبت برای هر مشتری سازمانی یک پیگیری هدیه ساخته می‌شود تا هیچ سفارش فصلی از دست نرود."
          action={canManage ? <Button onClick={() => defaults.mutate()}>افزودن مناسبت‌های رایج</Button> : undefined} /></Card>
      ) : (
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
          {rows.map((o) => {
            const inWindow = o.days_left <= o.lead_days;
            return (
              <section key={o.id} className={cn("space-y-3 rounded-2xl border bg-card p-4 shadow-sm", inWindow && o.active ? "border-accent" : "border-line", !o.active && "opacity-70")}>
                <div className="flex items-start gap-3">
                  <div className="flex w-14 shrink-0 flex-col items-center rounded-xl bg-danger-soft py-1.5 text-danger">
                    <span className="num text-lg font-extrabold leading-none">{faDigits(o.jday)}</span><span className="text-[10.5px]">{MONTHS[o.jmonth - 1]}</span>
                  </div>
                  <div className="min-w-0 flex-1">
                    <h3 className="font-extrabold">{o.name}</h3>
                    <div className="text-xs text-hint"><Num>{faDigits(o.days_left)}</Num> روز مانده <span className="mx-1">|</span> پیگیری از <Num>{faDigits(o.lead_days)}</Num> روز قبل</div>
                  </div>
                  {canManage && <Switch checked={o.active} onChange={() => toggle.mutate(o)} label="فعال" />}
                </div>
                <Progress value={o.members ? (o.fired / o.members) * 100 : 0} tone={inWindow ? "warning" : "accent"} label="پیشرفت پیگیری‌ها" />
                <div className="flex flex-wrap items-center gap-1.5 text-xs">
                  <Badge tone="brand"><Num>{faDigits(o.members)}</Num> {o.entity === "company" ? "شرکت" : "شخص"}</Badge>
                  <Badge tone={o.fired ? "success" : "neutral"}><Num>{faDigits(o.fired)}</Num> پیگیری ساخته شد</Badge>
                  {inWindow && o.active && <Badge tone="warning" dot>زمان پیگیری</Badge>}
                  {!o.group_ids?.length && <Badge tone="danger">گروهی انتخاب نشده</Badge>}
                </div>
                {canManage && <div className="flex gap-1.5">
                  {inWindow && o.active && <Button size="sm" loading={run.isPending} onClick={() => run.mutate(o.id)}><Play size={14} aria-hidden /> ساخت پیگیری‌ها</Button>}
                  <Button size="sm" variant="ghost" onClick={() => setEdit({ ...o, activity_type_id: o.activity_type_id ?? "", fallback_owner_id: o.fallback_owner_id ?? "" })}><Pencil size={14} aria-hidden /> ویرایش</Button>
                  <Button size="sm" variant="ghost" onClick={() => setDel(o)} aria-label="حذف"><Trash2 size={14} aria-hidden /></Button>
                </div>}
              </section>
            );
          })}
        </div>
      )}
      {edit && <OccasionEditor value={edit} onClose={() => setEdit(null)} />}
      <ConfirmDialog open={!!del} onClose={() => setDel(null)} danger confirmLabel="حذف" busy={remove.isPending} title="حذف مناسبت؟"
        message={del ? `«${del.name}» حذف می‌شود؛ پیگیری‌هایی که قبلاً ساخته شده‌اند می‌مانند.` : ""} onConfirm={() => remove.mutate(del.id)} />
    </div>
  );
}

const strip = (o: any) => ({ name: o.name, jmonth: o.jmonth, jday: o.jday, lead_days: o.lead_days, entity: o.entity, group_ids: o.group_ids ?? [],
  activity_type_id: o.activity_type_id || null, title: o.title, fallback_owner_id: o.fallback_owner_id || null, active: o.active });

function OccasionEditor({ value, onClose }: { value: any; onClose: () => void }) {
  const qc = useQueryClient(); const toast = useToast();
  const [v, setV] = useState<any>(value);
  const [err, setErr] = useState<string | null>(null);
  const set = (k: string, x: any) => setV((o: any) => ({ ...o, [k]: x }));
  const groups = useQuery<any[]>({ queryKey: ["contact-groups", v.entity], queryFn: () => api(`/contact-groups?entity=${v.entity}`) });
  const types = useActivityTypes();
  const users = useUsers();
  const save = useMutation({
    mutationFn: () => v.id ? api(`/acquisition/occasions/${v.id}`, { method: "PUT", json: strip(v) }) : api("/acquisition/occasions", { method: "POST", json: strip(v) }),
    onSuccess: () => { toast.success("مناسبت ذخیره شد"); qc.invalidateQueries({ queryKey: ["occasions"] }); onClose(); },
    onError: (e: any) => setErr(e.message),
  });
  const days = v.jmonth <= 6 ? 31 : 30;
  return (
    <Modal open onClose={onClose} title={v.id ? "ویرایش مناسبت" : "مناسبت جدید"}>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="نام مناسبت" className="sm:col-span-2">{(p) => <Input {...p} value={v.name} onChange={(e) => set("name", e.target.value)} placeholder="شب یلدا" />}</Field>
        <Field label="روز">{(p) => <Select {...p} className="w-full" value={v.jday} onChange={(e) => set("jday", Number(e.target.value))}>{Array.from({ length: days }, (_, i) => <option key={i} value={i + 1}>{faDigits(i + 1)}</option>)}</Select>}</Field>
        <Field label="ماه">{(p) => <Select {...p} className="w-full" value={v.jmonth} onChange={(e) => set("jmonth", Number(e.target.value))}>{MONTHS.map((m, i) => <option key={m} value={i + 1}>{m}</option>)}</Select>}</Field>
        <Field label="چند روز قبل">{(p) => <Input {...p} type="number" min={0} max={90} value={v.lead_days} onChange={(e) => set("lead_days", Number(e.target.value))} />}</Field>
        <Field label="برای">{(p) => <Select {...p} className="w-full" value={v.entity} onChange={(e) => setV({ ...v, entity: e.target.value, group_ids: [] })}><option value="company">شرکت‌ها</option><option value="person">اشخاص</option></Select>}</Field>
        <div className="sm:col-span-2">
          <div className="mb-1 text-sm font-medium text-hint">گروه‌ها</div>
          <div className="flex flex-wrap gap-1.5">
            {(groups.data ?? []).map((g: any) => {
              const on = v.group_ids.includes(g.id);
              return <button key={g.id} type="button" aria-pressed={on} onClick={() => set("group_ids", on ? v.group_ids.filter((x: string) => x !== g.id) : [...v.group_ids, g.id])}
                className={cn("rounded-full border px-3 py-1 text-xs transition", on ? "border-accent bg-accent text-on-accent" : "border-line text-hint hover:text-text")}>{g.name} <Num>{faDigits(g.count)}</Num></button>;
            })}
            {groups.data?.length === 0 && <span className="text-xs text-hint">گروهی تعریف نشده است.</span>}
          </div>
        </div>
        <Field label="عنوان فعالیت" hint="{occasion} و {name} جایگزین می‌شوند" className="sm:col-span-2">{(p) => <Input {...p} value={v.title} onChange={(e) => set("title", e.target.value)} />}</Field>
        <Field label="نوع فعالیت">{(p) => <Select {...p} className="w-full" value={v.activity_type_id} onChange={(e) => set("activity_type_id", e.target.value)}><option value="">تماس (خودکار)</option>{(types.data?.types ?? []).map((t: any) => <option key={t.id} value={t.id}>{t.name}</option>)}</Select>}</Field>
        <Field label="مسئول اگر مخاطب مسئول ندارد">{(p) => <Select {...p} className="w-full" value={v.fallback_owner_id} onChange={(e) => set("fallback_owner_id", e.target.value)}><option value="">مالک سیستم</option>{(users.data ?? []).filter((u: any) => !u.deleted_at || u.id === v.fallback_owner_id).map((u: any) => <option key={u.id} value={u.id}>{u.full_name}</option>)}</Select>}</Field>
        <label className="flex items-center gap-2 text-sm"><Switch checked={v.active} onChange={(x) => set("active", x)} label="فعال" /> فعال</label>
      </div>
      {err && <p role="alert" className="mt-3 text-sm text-danger">{err}</p>}
      <div className="mt-4 flex justify-end gap-2"><Button variant="ghost" onClick={onClose}>انصراف</Button><Button loading={save.isPending} onClick={() => save.mutate()}>ذخیره</Button></div>
    </Modal>
  );
}
