"use client";
// Web forms (SPEC 12.1, Didar «فرم‌ساز»): build a form, put the link/embed code on the site; each submission makes a
// person and a lead card. The hero shows every number a manager needs; each form card carries its link, QR and code.
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowDown, ArrowUp, ClipboardList, Code2, FileCheck2, Inbox, Pencil, Plus, ShieldBan, Trash2, Webhook } from "lucide-react";
import { api } from "@/lib/api";
import { faDigits } from "@/lib/fa";
import { jDateTime } from "@/lib/jalali";
import { useUsers } from "@/lib/pipelines";
import { Badge, Button, Card, CardSkeleton, ConfirmDialog, Drawer, Empty, ErrorState, Field, Glance, Input, ListSkeleton, Modal, Num, Select, Switch, cn, useToast } from "@/components/ui";
import { LinkRow, QrBox } from "@/components/acquisition/shared";

const TYPES: Record<string, string> = { text: "متن کوتاه", textarea: "متن بلند", phone: "موبایل", email: "ایمیل", number: "عدد", date: "تاریخ", select: "انتخابی", multiselect: "چندانتخابی", checkbox: "تیک" };
const MAPS: Record<string, string> = { "person.first_name": "نام", "person.last_name": "نام خانوادگی", "person.mobile": "موبایل", "person.email": "ایمیل", "person.city": "شهر", "person.birthday": "تاریخ تولد", note: "توضیحات کارت", none: "ذخیره نشود" };
const blank = () => ({
  name: "", active: true, club_join: false, confirmation_sms: "", success_message: "", redirect_url: "", notify_user_ids: [] as string[],
  fields: [{ key: "name", label: "نام و نام خانوادگی", type: "text", maps_to: "person.first_name", required: true }, { key: "mobile", label: "موبایل", type: "phone", maps_to: "person.mobile", required: true }, { key: "msg", label: "پیام", type: "textarea", maps_to: "note" }] as any[],
  target: { kind: "case", pipeline_id: "", stage_id: "" }, owner_rule: { mode: "assignment", user_id: "" }, captcha: { honeypot: true, min_seconds: 3, rate_per_hour: 20 },
});

export default function Forms() {
  const qc = useQueryClient(); const toast = useToast();
  const forms = useQuery<any[]>({ queryKey: ["forms"], queryFn: () => api("/forms") });
  const [edit, setEdit] = useState<any>(null);
  const [subs, setSubs] = useState<any>(null);
  const [del, setDel] = useState<any>(null);
  const remove = useMutation({ mutationFn: (id: string) => api(`/forms/${id}`, { method: "DELETE" }), onSuccess: () => { setDel(null); toast.success("فرم حذف شد"); qc.invalidateQueries({ queryKey: ["forms"] }); } });
  const copy = async (t: string, what: string) => { try { await navigator.clipboard.writeText(t); toast.success(`${what} کپی شد`); } catch { toast.error("کپی انجام نشد"); } };
  const rows = forms.data ?? [];
  const total = rows.reduce((a, f) => a + (f.submissions || 0), 0);
  const active = rows.filter((f) => f.active).length;
  const best = [...rows].sort((a, b) => b.submissions - a.submissions)[0];
  return (
    <div className="space-y-4">
      <Glance title="فرم‌های وب" icon={ClipboardList} description="فرم سایت، لینک مستقیم یا کد جاسازی؛ هر ثبت یک مخاطب و کارت سرنخ می‌سازد."
        actions={<Button onClick={() => setEdit(blank())}><Plus size={16} aria-hidden /> فرم جدید</Button>}
        groups={rows.length ? [{ tiles: [
          { label: "فرم", value: <Num>{faDigits(rows.length)}</Num>, icon: ClipboardList, tone: "brand" },
          { label: "فعال", value: <Num>{faDigits(active)}</Num>, icon: FileCheck2, tone: "success", zero: !active },
          { label: "ثبت", value: <Num>{faDigits(total)}</Num>, icon: Inbox, tone: "info", zero: !total },
          { label: "پربازده", value: <Num>{faDigits(best?.submissions ?? 0)}</Num>, hint: best?.submissions ? best.name : undefined, icon: ArrowUp, tone: "warning", zero: !best?.submissions },
        ] }] : []} />
      {forms.isLoading ? <CardSkeleton n={3} /> : forms.isError ? <Card><ErrorState onRetry={() => forms.refetch()} /></Card> : !rows.length ? (
        <Card tone="flat"><Empty icon={<ClipboardList size={22} />} title="هنوز فرمی نساخته‌اید" hint="فرم «تماس با ما» یا «درخواست کاتالوگ» بسازید و لینکش را در سایت یا اینستاگرام بگذارید."
          action={<Button onClick={() => setEdit(blank())}>ساخت اولین فرم</Button>} /></Card>
      ) : (
        <div className="grid gap-3 lg:grid-cols-2">
          {rows.map((f) => (
            <section key={f.id} className={cn("flex gap-4 rounded-2xl border border-line bg-card p-4 shadow-sm", !f.active && "opacity-75")}>
              <QrBox text={f.share_link} name={`form-${f.name}`} size={96} />
              <div className="min-w-0 flex-1 space-y-2">
                <div className="flex items-center gap-2">
                  <h3 className="min-w-0 flex-1 truncate font-extrabold">{f.name}</h3>
                  <Badge tone={f.active ? "success" : "neutral"} dot>{f.active ? "فعال" : "غیرفعال"}</Badge>
                </div>
                <div className="flex flex-wrap gap-1.5 text-xs"><Badge tone="brand"><Num>{faDigits(f.submissions)}</Num> ثبت</Badge><Badge>{f.target?.kind === "deal" ? "معامله" : "کارت"}</Badge><Badge><Num>{faDigits(f.fields.length)}</Num> فیلد</Badge>{f.club_join && <Badge tone="info">باشگاه</Badge>}</div>
                <LinkRow url={f.share_link} />
                <div className="flex flex-wrap gap-1.5">
                  <Button size="sm" variant="outline" onClick={() => setEdit({ ...blank(), ...f, confirmation_sms: f.confirmation_sms ?? "", redirect_url: f.redirect_url ?? "", target: { stage_id: "", ...f.target }, owner_rule: { mode: "assignment", user_id: "", ...f.owner_rule } })}><Pencil size={14} aria-hidden /> ویرایش</Button>
                  <Button size="sm" variant="ghost" onClick={() => setSubs(f)}><Inbox size={14} aria-hidden /> ثبت‌ها</Button>
                  <Button size="sm" variant="ghost" onClick={() => copy(f.embed_code, "کد جاسازی")}><Code2 size={14} aria-hidden /> کد سایت</Button>
                  <Button size="sm" variant="ghost" onClick={() => copy(`${f.webhook_url}\nX-Form-Secret: ${f.webhook_secret}`, "وبهوک")} title="برای گرویتی فرم، پرس‌لاین یا n8n"><Webhook size={14} aria-hidden /> وبهوک</Button>
                  <Button size="sm" variant="ghost" aria-label="حذف" onClick={() => setDel(f)}><Trash2 size={14} aria-hidden /></Button>
                </div>
              </div>
            </section>
          ))}
        </div>
      )}
      {edit && <FormEditor value={edit} onClose={() => setEdit(null)} />}
      <Submissions form={subs} onClose={() => setSubs(null)} />
      <ConfirmDialog open={!!del} onClose={() => setDel(null)} danger confirmLabel="حذف" busy={remove.isPending} title="حذف فرم؟"
        message={del ? `فرم «${del.name}» و سابقه‌ی ثبت‌هایش حذف می‌شود؛ مخاطبان و کارت‌های ساخته‌شده می‌مانند. لینکش هم از کار می‌افتد.` : ""} onConfirm={() => remove.mutate(del.id)} />
    </div>
  );
}

function Submissions({ form, onClose }: { form: any; onClose: () => void }) {
  const q = useQuery<any[]>({ queryKey: ["form-subs", form?.id], queryFn: () => api(`/forms/${form.id}/submissions`), enabled: !!form });
  return (
    <Drawer open={!!form} onClose={onClose} title={form ? `ثبت‌های «${form.name}»` : ""} side="left">
      <div className="p-3">
        {q.isLoading ? <ListSkeleton rows={6} /> : !q.data?.length ? <p className="py-8 text-center text-sm text-hint">هنوز ثبتی نیامده است.</p> : (
          <ul className="space-y-2">{q.data.map((s) => (
            <li key={s.id} className="flex items-center gap-2 rounded-xl border border-line p-2.5 text-sm">
              {s.status === "ok" ? <FileCheck2 size={16} className="text-success" aria-hidden /> : <ShieldBan size={16} className="text-danger" aria-hidden />}
              <div className="min-w-0 flex-1 leading-tight"><Num>{jDateTime(s.created_at)}</Num>
                <div className="truncate text-[11px] text-hint">{s.status === "ok" ? (Object.values(s.utm ?? {}).join(" / ") || "بدون UTM") : `مسدود: ${s.reason}`}</div></div>
              {s.item_id && <a href={`/cases/${s.item_id}`} className="text-xs text-brand">کارت</a>}
            </li>))}</ul>
        )}
      </div>
    </Drawer>
  );
}

function FormEditor({ value, onClose }: { value: any; onClose: () => void }) {
  const qc = useQueryClient(); const toast = useToast();
  const [v, setV] = useState<any>(value);
  const [err, setErr] = useState<string | null>(null);
  const set = (k: string, x: any) => setV((o: any) => ({ ...o, [k]: x }));
  const pls = useQuery<any>({ queryKey: ["pipelines", v.target.kind], queryFn: () => api(`/pipelines?kind=${v.target.kind}`) });
  const users = useUsers();
  const stages = (pls.data?.items ?? []).find((p: any) => p.id === v.target.pipeline_id)?.stages ?? [];
  const setField = (i: number, k: string, x: any) => set("fields", v.fields.map((f: any, j: number) => (j === i ? { ...f, [k]: x } : f)));
  const moveField = (i: number, d: number) => { const l = [...v.fields]; const j = i + d; if (j < 0 || j >= l.length) return; [l[i], l[j]] = [l[j], l[i]]; set("fields", l); };
  const save = useMutation({
    mutationFn: () => {
      const body = { ...v, confirmation_sms: v.confirmation_sms || null, success_message: v.success_message || null, redirect_url: v.redirect_url || null,
        target: { kind: v.target.kind, pipeline_id: v.target.pipeline_id, stage_id: v.target.stage_id || null },
        owner_rule: v.owner_rule.mode === "fixed" && v.owner_rule.user_id ? v.owner_rule : { mode: "assignment" } };
      return v.id ? api(`/forms/${v.id}`, { method: "PUT", json: body }) : api("/forms", { method: "POST", json: body });
    },
    onSuccess: () => { toast.success("فرم ذخیره شد"); qc.invalidateQueries({ queryKey: ["forms"] }); onClose(); },
    onError: (e: any) => setErr(e.message),
  });
  return (
    <Modal open onClose={onClose} title={v.id ? "ویرایش فرم" : "فرم جدید"} size="lg">
      <div className="space-y-4">
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="نام فرم">{(p) => <Input {...p} value={v.name} onChange={(e) => set("name", e.target.value)} placeholder="درخواست کاتالوگ هدایای سازمانی" />}</Field>
          <Field label="مقصد">{(p) => <Select {...p} className="w-full" value={v.target.kind} onChange={(e) => set("target", { kind: e.target.value, pipeline_id: "", stage_id: "" })}><option value="case">کارت سرنخ</option><option value="deal">معامله</option></Select>}</Field>
          <Field label="کاریز">{(p) => <Select {...p} className="w-full" value={v.target.pipeline_id} onChange={(e) => set("target", { ...v.target, pipeline_id: e.target.value, stage_id: "" })}><option value="">انتخاب کنید…</option>{(pls.data?.items ?? []).map((x: any) => <option key={x.id} value={x.id}>{x.name}</option>)}</Select>}</Field>
          <Field label="مرحله">{(p) => <Select {...p} className="w-full" value={v.target.stage_id} disabled={!v.target.pipeline_id} onChange={(e) => set("target", { ...v.target, stage_id: e.target.value })}><option value="">مرحله اول</option>{stages.map((s: any) => <option key={s.id} value={s.id}>{s.name}</option>)}</Select>}</Field>
          <Field label="مسئول">{(p) => <Select {...p} className="w-full" value={v.owner_rule.mode === "fixed" ? v.owner_rule.user_id : ""} onChange={(e) => set("owner_rule", e.target.value ? { mode: "fixed", user_id: e.target.value } : { mode: "assignment", user_id: "" })}><option value="">تخصیص خودکار</option>{(users.data ?? []).filter((u: any) => !u.deleted_at || u.id === v.owner_rule.user_id).map((u: any) => <option key={u.id} value={u.id}>{u.full_name}</option>)}</Select>}</Field>
          <Field label="پیام پس از ثبت">{(p) => <Input {...p} value={v.success_message} onChange={(e) => set("success_message", e.target.value)} placeholder="ممنون! همکاران ما تماس می‌گیرند." />}</Field>
        </div>
        <div>
          <div className="mb-1.5 flex items-center"><span className="flex-1 text-sm font-bold">فیلدها</span>
            <Button size="sm" variant="ghost" onClick={() => set("fields", [...v.fields, { key: `f${v.fields.length + 1}`, label: "", type: "text", maps_to: "note" }])}><Plus size={14} aria-hidden /> فیلد</Button></div>
          <div className="space-y-1.5">
            {v.fields.map((f: any, i: number) => (
              <div key={i} className="flex flex-wrap items-center gap-1.5 rounded-xl border border-line bg-card2 p-2">
                <div className="flex flex-col"><button type="button" aria-label="بالا" onClick={() => moveField(i, -1)} className="text-hint hover:text-text"><ArrowUp size={12} /></button><button type="button" aria-label="پایین" onClick={() => moveField(i, 1)} className="text-hint hover:text-text"><ArrowDown size={12} /></button></div>
                <Input aria-label="برچسب" className="min-w-32 flex-1" placeholder="برچسب" value={f.label} onChange={(e) => setField(i, "label", e.target.value)} />
                <Select aria-label="نوع" value={f.type} onChange={(e) => setField(i, "type", e.target.value)}>{Object.entries(TYPES).map(([k, t]) => <option key={k} value={k}>{t}</option>)}</Select>
                <Select aria-label="ذخیره در" value={f.maps_to} onChange={(e) => setField(i, "maps_to", e.target.value)}>{Object.entries(MAPS).map(([k, t]) => <option key={k} value={k}>{t}</option>)}</Select>
                {(f.type === "select" || f.type === "multiselect") && <Input aria-label="گزینه‌ها" className="w-full" placeholder="گزینه‌ها با ویرگول" value={(f.options ?? []).join("، ")} onChange={(e) => setField(i, "options", e.target.value.split(/[,،]/).map((x) => x.trim()).filter(Boolean))} />}
                <label className="flex items-center gap-1 text-xs"><input type="checkbox" checked={!!f.required} onChange={(e) => setField(i, "required", e.target.checked)} /> الزامی</label>
                <button type="button" aria-label="حذف فیلد" onClick={() => set("fields", v.fields.filter((_: any, j: number) => j !== i))} className="flex h-8 w-8 items-center justify-center rounded-md text-hint hover:bg-danger-soft hover:text-danger"><Trash2 size={14} /></button>
              </div>
            ))}
          </div>
        </div>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="پیامک تأیید به مشتری" hint="{name} جایگزین می‌شود؛ خالی = بدون پیامک">{(p) => <Input {...p} value={v.confirmation_sms} onChange={(e) => set("confirmation_sms", e.target.value)} />}</Field>
          <Field label="انتقال پس از ثبت (اختیاری)">{(p) => <Input {...p} dir="ltr" value={v.redirect_url} onChange={(e) => set("redirect_url", e.target.value)} placeholder="https://farazhonar.com/thanks" />}</Field>
          <div className="sm:col-span-2">
            <div className="mb-1 text-sm font-medium text-hint">خبر به همکاران</div>
            <div className="flex flex-wrap gap-1.5">{(users.data ?? []).filter((u: any) => !u.deleted_at || v.notify_user_ids.includes(u.id)).map((u: any) => { const on = v.notify_user_ids.includes(u.id); return (
              <button key={u.id} type="button" aria-pressed={on} onClick={() => set("notify_user_ids", on ? v.notify_user_ids.filter((x: string) => x !== u.id) : [...v.notify_user_ids, u.id])}
                className={cn("rounded-full border px-3 py-1 text-xs transition", on ? "border-accent bg-accent text-on-accent" : "border-line text-hint hover:text-text")}>{u.full_name}</button>); })}</div>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-x-6 gap-y-2 rounded-xl bg-ov p-3 text-sm">
          <label className="flex items-center gap-2"><Switch checked={v.active} onChange={(x) => set("active", x)} label="فعال" /> فعال</label>
          <label className="flex items-center gap-2"><Switch checked={v.club_join} onChange={(x) => set("club_join", x)} label="عضویت باشگاه" /> عضویت در باشگاه</label>
          <label className="flex items-center gap-2"><Switch checked={!!v.captcha.honeypot} onChange={(x) => set("captcha", { ...v.captcha, honeypot: x })} label="ضدربات" /> ضدربات پنهان</label>
          <label className="flex items-center gap-1.5">حداقل <Input aria-label="حداقل ثانیه" type="number" className="w-16" value={v.captcha.min_seconds} onChange={(e) => set("captcha", { ...v.captcha, min_seconds: Number(e.target.value) })} /> ثانیه</label>
          <label className="flex items-center gap-1.5">سقف <Input aria-label="سقف ثبت در ساعت" type="number" className="w-16" value={v.captcha.rate_per_hour} onChange={(e) => set("captcha", { ...v.captcha, rate_per_hour: Number(e.target.value) })} /> ثبت در ساعت</label>
        </div>
      </div>
      {err && <p role="alert" className="mt-3 text-sm text-danger">{err}</p>}
      <div className="mt-4 flex justify-end gap-2"><Button variant="ghost" onClick={onClose}>انصراف</Button><Button loading={save.isPending} onClick={() => save.mutate()}>ذخیره</Button></div>
    </Modal>
  );
}
