"use client";
// Web-form builder (SPEC 12.1): fields with mapping, target pipeline, owner, anti-spam, share link / embed code / webhook URL, submissions.
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { faDigits } from "@/lib/fa";
import { jDateTime } from "@/lib/jalali";
import { Badge, Button, Card, Input, Select } from "@/components/ui";

const TYPES: Record<string, string> = { text: "متن کوتاه", textarea: "متن بلند", phone: "موبایل", email: "ایمیل", select: "انتخابی", checkbox: "چک‌باکس" };
const MAPS: Record<string, string> = { "person.first_name": "نام", "person.last_name": "نام خانوادگی", "person.mobile": "موبایل", "person.email": "ایمیل", "person.city": "شهر", "deal.title": "عنوان", note: "یادداشت/توضیحات" };
const blank = () => ({ name: "", fields: [{ key: "name", label: "نام", type: "text", maps_to: "person.first_name", required: true }, { key: "mobile", label: "موبایل", type: "phone", maps_to: "person.mobile", required: true }] as any[], target: { kind: "case", pipeline_id: "" }, club_join: false, confirmation_sms: "", success_message: "", captcha: { honeypot: true, min_seconds: 3, rate_per_hour: 20 }, active: true });

export default function Forms() {
  const qc = useQueryClient();
  const forms = useQuery<any[]>({ queryKey: ["forms"], queryFn: () => api("/forms") });
  const pls = useQuery<any[]>({ queryKey: ["pipelines-all"], queryFn: () => api("/pipelines").catch(() => []) });
  const [edit, setEdit] = useState<any>(null); const [subs, setSubs] = useState<{ id: string; rows: any[] } | null>(null); const [err, setErr] = useState<string | null>(null);
  const save = useMutation({ mutationFn: (f: any) => f.id ? api(`/forms/${f.id}`, { method: "PUT", json: f }) : api("/forms", { method: "POST", json: f }), onSuccess: () => { setEdit(null); setErr(null); qc.invalidateQueries({ queryKey: ["forms"] }); }, onError: (e: any) => setErr(e.message) });
  const setField = (i: number, k: string, v: any) => setEdit({ ...edit, fields: edit.fields.map((f: any, j: number) => j === i ? { ...f, [k]: v } : f) });
  return (
    <div className="max-w-5xl space-y-4"><div className="flex items-center gap-3"><h1 className="text-xl font-bold">فرم‌های وب</h1><Button onClick={() => setEdit(blank())}>فرم جدید</Button></div>
      {edit && <Card className="space-y-3" >
        <Input placeholder="نام فرم" value={edit.name} onChange={(e) => setEdit({ ...edit, name: e.target.value })} />
        <div className="flex gap-2"><Select aria-label="نوع مقصد" value={edit.target.kind} onChange={(e) => setEdit({ ...edit, target: { kind: e.target.value, pipeline_id: "" } })}><option value="case">کارت</option><option value="deal">معامله</option></Select>
          <Select aria-label="کاریز مقصد" value={edit.target.pipeline_id} onChange={(e) => setEdit({ ...edit, target: { ...edit.target, pipeline_id: e.target.value } })}><option value="">کاریز…</option>{(pls.data ?? []).filter((p: any) => p.kind === edit.target.kind).map((p: any) => <option key={p.id} value={p.id}>{p.name}</option>)}</Select></div>
        {edit.fields.map((f: any, i: number) => <div key={i} className="flex flex-wrap items-center gap-2 rounded border p-2">
          <Input className="w-40" placeholder="برچسب" value={f.label} onChange={(e) => setField(i, "label", e.target.value)} />
          <Select aria-label="نوع فیلد" value={f.type} onChange={(e) => setField(i, "type", e.target.value)}>{Object.entries(TYPES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select>
          <Select aria-label="نگاشت به" value={f.maps_to} onChange={(e) => setField(i, "maps_to", e.target.value)}>{Object.entries(MAPS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select>
          {f.type === "select" && <Input className="w-48" placeholder="گزینه‌ها با ویرگول" value={(f.options ?? []).join("،")} onChange={(e) => setField(i, "options", e.target.value.split(/[,،]/).map((s) => s.trim()).filter(Boolean))} />}
          <label className="text-sm"><input type="checkbox" checked={!!f.required} onChange={(e) => setField(i, "required", e.target.checked)} /> الزامی</label>
          <button className="text-red-600" aria-label="حذف فیلد" onClick={() => setEdit({ ...edit, fields: edit.fields.filter((_: any, j: number) => j !== i) })}>✕</button></div>)}
        <Button variant="outline" onClick={() => setEdit({ ...edit, fields: [...edit.fields, { key: `f${edit.fields.length + 1}`, label: "", type: "text", maps_to: "note" }] })}>+ فیلد</Button>
        <div className="flex flex-wrap gap-4 text-sm"><label><input type="checkbox" checked={edit.club_join} onChange={(e) => setEdit({ ...edit, club_join: e.target.checked })} /> عضویت خودکار در باشگاه</label>
          <label><input type="checkbox" checked={edit.captcha.honeypot} onChange={(e) => setEdit({ ...edit, captcha: { ...edit.captcha, honeypot: e.target.checked } })} /> ضدرباتِ پنهان</label>
          <label>حداقل ثانیه <input className="w-14 rounded border px-1" type="number" value={edit.captcha.min_seconds} onChange={(e) => setEdit({ ...edit, captcha: { ...edit.captcha, min_seconds: Number(e.target.value) } })} /></label>
          <label>سقف ثبت در ساعت از هر IP <input className="w-14 rounded border px-1" type="number" value={edit.captcha.rate_per_hour} onChange={(e) => setEdit({ ...edit, captcha: { ...edit.captcha, rate_per_hour: Number(e.target.value) } })} /></label></div>
        <Input placeholder="پیامک تأیید به مشتری (اختیاری؛ {name} مجاز است)" value={edit.confirmation_sms ?? ""} onChange={(e) => setEdit({ ...edit, confirmation_sms: e.target.value })} />
        {err && <p role="alert" className="text-sm text-red-600">{err}</p>}
        <div className="flex gap-2"><Button onClick={() => save.mutate({ ...edit, confirmation_sms: edit.confirmation_sms || null, success_message: edit.success_message || null })}>ذخیره</Button><Button variant="ghost" onClick={() => setEdit(null)}>انصراف</Button></div></Card>}
      <div className="space-y-2">{(forms.data ?? []).map((f) => <Card key={f.id} className="space-y-1 text-sm">
        <div className="flex items-center gap-2"><b>{f.name}</b>{!f.active && <Badge tone="red">غیرفعال</Badge>}<span className="text-stone-500">{faDigits(f.submissions)} ثبت</span>
          <button className="text-brand" onClick={() => setEdit({ ...f, confirmation_sms: f.confirmation_sms ?? "" })}>ویرایش</button>
          <button className="text-brand" onClick={async () => setSubs({ id: f.id, rows: await api(`/forms/${f.id}/submissions`) })}>ثبت‌ها</button></div>
        <div dir="ltr" className="break-all text-xs text-stone-600">لینک: {f.share_link}</div><div dir="ltr" className="break-all text-xs text-stone-600">{f.embed_code}</div>
        <div dir="ltr" className="break-all text-xs text-stone-600">Webhook: {f.webhook_url} (header X-Form-Secret)</div></Card>)}</div>
      {subs && <Card className="text-sm"><div className="mb-2 flex justify-between"><b>آخرین ثبت‌ها</b><button onClick={() => setSubs(null)}>بستن</button></div>
        <table className="w-full"><tbody>{subs.rows.map((s) => <tr key={s.id} className="border-t"><td className="p-1">{jDateTime(s.created_at)}</td><td>{s.status === "ok" ? "ثبت شد" : `مسدود (${s.reason})`}</td><td>{Object.values(s.utm ?? {}).join(" / ")}</td></tr>)}</tbody></table></Card>}
    </div>);
}
