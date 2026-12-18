"use client";
// Surveys (SPEC 12.2, Didar «نظرسنجی»): NPS, satisfaction and per-colleague scores at a glance; each survey card opens its
// results; the editor builds the questions. Sending happens from a person's profile («ارسال نظرسنجی»).
import { useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Frown, Gauge, MessageSquareText, Pencil, Plus, Smile, Star, Target, Trash2 } from "lucide-react";
import { api } from "@/lib/api";
import { faDigits } from "@/lib/fa";
import { jDateTime } from "@/lib/jalali";
import { Badge, Button, Card, CardSkeleton, Drawer, Empty, ErrorState, Field, Glance, Input, ListSkeleton, Modal, Num, Progress, Select, Switch, Textarea, cn, useToast } from "@/components/ui";

const QT: Record<string, string> = { nps: "NPS (۰ تا ۱۰)", csat: "رضایت (۱ تا ۵)", staff: "امتیاز به همکار", single: "تک‌گزینه‌ای", text: "متن آزاد" };
const fmt = (v: number | null | undefined, d = 1) => (v == null ? "—" : faDigits(Number(v).toFixed(d).replace(/\.0+$/, "")));
const npsTone = (v: number | null | undefined) => (v == null ? "neutral" : v >= 50 ? "success" : v >= 0 ? "warning" : "danger") as any;

export default function Surveys() {
  const list = useQuery<any[]>({ queryKey: ["surveys"], queryFn: () => api("/surveys") });
  const all = useQuery<any>({ queryKey: ["survey-results", "all"], queryFn: () => api("/surveys/results") });
  const [edit, setEdit] = useState<any>(null);
  const [res, setRes] = useState<any>(null);
  const r = all.data;
  const low = (r?.staff ?? []).reduce((a: number, x: any) => a + x.low, 0);
  return (
    <div className="space-y-4">
      <Glance title="نظرسنجی‌ها" icon={Target} description="رضایت مشتریان و امتیاز همکاران؛ ارسال از پروفایل هر شخص یا خودکار بعد از خرید و بستن تیکت."
        actions={<Button onClick={() => setEdit({ name: "", reward_points: 0, low_score_threshold: 2, active: true, thank_you: "", sms_text: "", questions: [{ id: "nps", type: "nps", label: "چقدر ما را به دوستانتان پیشنهاد می‌کنید؟", required: true }, { id: "csat", type: "csat", label: "رضایت کلی شما از خرید؟", required: true }, { id: "c", type: "text", label: "چه چیزی را بهتر کنیم؟" }] })}><Plus size={16} aria-hidden /> نظرسنجی جدید</Button>}
        groups={r ? [{ caption: "همه‌ی پاسخ‌ها", tiles: [
          { label: "پاسخ", value: <Num>{faDigits(r.responses)}</Num>, icon: MessageSquareText, tone: "brand", zero: !r.responses },
          { label: "NPS", value: <Num>{fmt(r.nps, 0)}</Num>, icon: Gauge, tone: npsTone(r.nps), zero: r.nps == null },
          { label: "رضایت", value: <Num>{r.csat_avg == null ? "—" : `${fmt(r.csat_avg)} از ۵`}</Num>, icon: Smile, tone: "success", zero: r.csat_avg == null },
          { label: "ناراضی", value: <Num>{faDigits(low)}</Num>, icon: Frown, tone: "danger", zero: !low },
        ] }] : []} />
      {list.isLoading ? <CardSkeleton n={3} /> : list.isError ? <Card><ErrorState onRetry={() => list.refetch()} /></Card> : !list.data?.length ? (
        <Card tone="flat"><Empty icon={<Target size={22} />} title="هنوز نظرسنجی ندارید" hint="یک نظرسنجی کوتاه NPS بسازید؛ از پروفایل هر مشتری با یک دکمه برایش پیامک می‌شود." /></Card>
      ) : (
        <div className="grid gap-3 lg:grid-cols-[minmax(0,1fr)_360px]">
          <div className="grid gap-3 md:grid-cols-2">
            {list.data.map((s) => <SurveyCard key={s.id} s={s} onEdit={() => setEdit({ ...s, thank_you: s.thank_you ?? "", sms_text: s.sms_text ?? "" })} onOpen={() => setRes(s)} />)}
          </div>
          <Card title="امتیاز همکاران">
            {all.isLoading ? <ListSkeleton rows={4} /> : !r?.staff?.length ? <p className="py-6 text-center text-sm text-hint">هنوز امتیازی به همکاران داده نشده است.</p> : (
              <ul className="space-y-2.5">{[...r.staff].sort((a: any, b: any) => b.avg - a.avg).map((x: any) => (
                <li key={x.user_id} className="space-y-1">
                  <div className="flex items-center gap-2 text-sm"><span className="flex-1 font-bold">{x.name}</span><Star size={13} className="text-warning" aria-hidden /><Num>{fmt(x.avg)}</Num><span className="text-xs text-hint">(<Num>{faDigits(x.count)}</Num>)</span>{x.low > 0 && <Badge tone="danger"><Num>{faDigits(x.low)}</Num> ناراضی</Badge>}</div>
                  <Progress value={(x.avg / 5) * 100} tone={x.avg >= 4 ? "success" : x.avg >= 3 ? "warning" : "danger"} label={x.name} />
                </li>))}</ul>
            )}
          </Card>
        </div>
      )}
      {edit && <SurveyEditor value={edit} onClose={() => setEdit(null)} />}
      <Results survey={res} onClose={() => setRes(null)} />
    </div>
  );
}

function SurveyCard({ s, onEdit, onOpen }: { s: any; onEdit: () => void; onOpen: () => void }) {
  const q = useQuery<any>({ queryKey: ["survey-results", s.id], queryFn: () => api(`/surveys/results?survey_id=${s.id}`) });
  const r = q.data;
  return (
    <section className={cn("space-y-3 rounded-2xl border border-line bg-card p-4 shadow-sm", !s.active && "opacity-70")}>
      <div className="flex items-start gap-2">
        <div className="min-w-0 flex-1"><h3 className="truncate font-extrabold">{s.name}</h3>
          <div className="flex flex-wrap gap-1.5 pt-1 text-xs"><Badge><Num>{faDigits(s.questions.length)}</Num> پرسش</Badge>{s.is_default_csat && <Badge tone="info">رضایت پشتیبانی</Badge>}{s.reward_points > 0 && <Badge tone="success"><Num>{faDigits(s.reward_points)}</Num> امتیاز هدیه</Badge>}{!s.active && <Badge>غیرفعال</Badge>}</div></div>
        <button aria-label="ویرایش" onClick={onEdit} className="flex h-8 w-8 items-center justify-center rounded-md text-hint hover:bg-ov hover:text-text"><Pencil size={15} /></button>
      </div>
      <div className="grid grid-cols-3 gap-2 text-center">
        {[["پاسخ", r ? faDigits(r.responses) : "…", "text-brand"], ["NPS", r ? fmt(r.nps, 0) : "…", r?.nps == null ? "text-hint" : r.nps >= 0 ? "text-success" : "text-danger"], ["رضایت", r ? fmt(r.csat_avg) : "…", "text-warning"]].map(([l, v, c]) => (
          <div key={l} className="rounded-xl bg-ov py-1.5"><div className={`num text-lg font-extrabold leading-tight ${c}`}>{v}</div><div className="text-[10.5px] text-hint">{l}</div></div>))}
      </div>
      <Button size="sm" variant="outline" className="w-full" onClick={onOpen}>پاسخ‌ها و نتایج</Button>
    </section>
  );
}

function Results({ survey, onClose }: { survey: any; onClose: () => void }) {
  const q = useQuery<any[]>({ queryKey: ["survey-responses", survey?.id], queryFn: () => api(`/surveys/${survey.id}/responses`), enabled: !!survey });
  return (
    <Drawer open={!!survey} onClose={onClose} title={survey ? `پاسخ‌های «${survey.name}»` : ""} side="left">
      <div className="p-3">
        {q.isLoading ? <ListSkeleton rows={5} /> : !q.data?.length ? <p className="py-8 text-center text-sm text-hint">هنوز پاسخی نیامده است.</p> : (
          <ul className="space-y-2">{q.data.map((x) => (
            <li key={x.id} className={cn("rounded-xl border p-2.5 text-sm", x.low ? "border-danger-solid bg-danger-soft" : "border-line")}>
              <div className="flex flex-wrap items-center gap-1.5"><Num className="text-xs text-hint">{jDateTime(x.at)}</Num><span className="flex-1" />
                {x.nps != null && <Badge tone={x.nps >= 9 ? "success" : x.nps >= 7 ? "warning" : "danger"}>NPS <Num>{faDigits(x.nps)}</Num></Badge>}
                {x.csat != null && <Badge tone="info">رضایت <Num>{faDigits(x.csat)}</Num></Badge>}
                {x.staff_rating != null && <Badge tone="brand">همکار <Num>{faDigits(x.staff_rating)}</Num></Badge>}</div>
              {x.comment && <p className="mt-1">{x.comment}</p>}
              <div className="mt-1 flex gap-3 text-xs">{x.person_id && <Link href={`/people/${x.person_id}`} className="text-brand">پروفایل</Link>}{x.followup_item_id && <Link href={`/cases/${x.followup_item_id}`} className="text-danger">کارت پیگیری</Link>}</div>
            </li>))}</ul>
        )}
      </div>
    </Drawer>
  );
}

function SurveyEditor({ value, onClose }: { value: any; onClose: () => void }) {
  const qc = useQueryClient(); const toast = useToast();
  const [v, setV] = useState<any>(value);
  const [err, setErr] = useState<string | null>(null);
  const set = (k: string, x: any) => setV((o: any) => ({ ...o, [k]: x }));
  const setQ = (i: number, k: string, x: any) => set("questions", v.questions.map((q: any, j: number) => (j === i ? { ...q, [k]: x } : q)));
  const save = useMutation({
    mutationFn: () => { const b = { ...v, thank_you: v.thank_you || undefined, sms_text: v.sms_text || undefined }; return v.id ? api(`/surveys/${v.id}`, { method: "PUT", json: b }) : api("/surveys", { method: "POST", json: b }); },
    onSuccess: () => { toast.success("نظرسنجی ذخیره شد"); qc.invalidateQueries({ queryKey: ["surveys"] }); onClose(); },
    onError: (e: any) => setErr(e.message),
  });
  return (
    <Modal open onClose={onClose} title={v.id ? "ویرایش نظرسنجی" : "نظرسنجی جدید"} size="lg">
      <div className="space-y-3">
        <Field label="نام">{(p) => <Input {...p} value={v.name} onChange={(e) => set("name", e.target.value)} placeholder="رضایت پس از خرید" />}</Field>
        <div>
          <div className="mb-1.5 flex items-center"><span className="flex-1 text-sm font-bold">پرسش‌ها</span><Button size="sm" variant="ghost" onClick={() => set("questions", [...v.questions, { id: `q${v.questions.length + 1}`, type: "text", label: "" }])}><Plus size={14} aria-hidden /> پرسش</Button></div>
          <div className="space-y-1.5">{v.questions.map((q: any, i: number) => (
            <div key={i} className="flex flex-wrap items-center gap-1.5 rounded-xl border border-line bg-card2 p-2">
              <Select aria-label="نوع پرسش" value={q.type} onChange={(e) => setQ(i, "type", e.target.value)}>{Object.entries(QT).map(([k, t]) => <option key={k} value={k}>{t}</option>)}</Select>
              <Input aria-label="متن پرسش" className="min-w-40 flex-1" placeholder="متن پرسش" value={q.label} onChange={(e) => setQ(i, "label", e.target.value)} />
              {q.type === "single" && <Input aria-label="گزینه‌ها" className="w-full" placeholder="گزینه‌ها با ویرگول" value={(q.options ?? []).join("، ")} onChange={(e) => setQ(i, "options", e.target.value.split(/[,،]/).map((x) => x.trim()).filter(Boolean))} />}
              <label className="flex items-center gap-1 text-xs"><input type="checkbox" checked={!!q.required} onChange={(e) => setQ(i, "required", e.target.checked)} /> الزامی</label>
              <button type="button" aria-label="حذف" onClick={() => set("questions", v.questions.filter((_: any, j: number) => j !== i))} className="flex h-8 w-8 items-center justify-center rounded-md text-hint hover:bg-danger-soft hover:text-danger"><Trash2 size={14} /></button>
            </div>))}</div>
        </div>
        <div className="grid gap-3 sm:grid-cols-3">
          <Field label="امتیاز هدیه باشگاه">{(p) => <Input {...p} type="number" min={0} value={v.reward_points} onChange={(e) => set("reward_points", Number(e.target.value))} />}</Field>
          <Field label="امتیاز ناراضی" hint="این عدد یا کمتر = کارت پیگیری">{(p) => <Input {...p} type="number" min={0} max={4} value={v.low_score_threshold} onChange={(e) => set("low_score_threshold", Number(e.target.value))} />}</Field>
          <label className="flex items-center gap-2 pt-6 text-sm"><Switch checked={v.active} onChange={(x) => set("active", x)} label="فعال" /> فعال</label>
        </div>
        <Field label="متن پیامک دعوت" hint="{name} و {link} جایگزین می‌شوند">{(p) => <Input {...p} value={v.sms_text} onChange={(e) => set("sms_text", e.target.value)} />}</Field>
        <Field label="پیام تشکر">{(p) => <Textarea {...p} rows={2} value={v.thank_you} onChange={(e) => set("thank_you", e.target.value)} />}</Field>
      </div>
      {err && <p role="alert" className="mt-3 text-sm text-danger">{err}</p>}
      <div className="mt-4 flex justify-end gap-2"><Button variant="ghost" onClick={onClose}>انصراف</Button><Button loading={save.isPending} onClick={() => save.mutate()}>ذخیره</Button></div>
    </Modal>
  );
}
