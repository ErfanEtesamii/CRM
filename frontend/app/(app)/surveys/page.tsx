"use client";
// Surveys (SPEC 12.2): list, create/edit questions, send SMS link, results (NPS, CSAT, per-colleague).
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { faDigits } from "@/lib/fa";
import { Button, Card, Input, Num, Select } from "@/components/ui";

const QT: Record<string, string> = { nps: "NPS (۰ تا ۱۰)", csat: "رضایت (۱ تا ۵)", staff: "امتیاز به همکار", single: "تک‌گزینه‌ای", text: "متن آزاد" };
export default function Surveys() {
  const qc = useQueryClient();
  const list = useQuery<any[]>({ queryKey: ["surveys"], queryFn: () => api("/surveys") });
  const [edit, setEdit] = useState<any>(null); const [res, setRes] = useState<any>(null); const [err, setErr] = useState<string | null>(null);
  const save = useMutation({ mutationFn: (s: any) => s.id ? api(`/surveys/${s.id}`, { method: "PUT", json: s }) : api("/surveys", { method: "POST", json: s }), onSuccess: () => { setEdit(null); setErr(null); qc.invalidateQueries({ queryKey: ["surveys"] }); }, onError: (e: any) => setErr(e.message) });
  const setQ = (i: number, k: string, v: any) => setEdit({ ...edit, questions: edit.questions.map((q: any, j: number) => j === i ? { ...q, [k]: v } : q) });
  return (
    <div className="space-y-4"><div className="flex items-center gap-3"><h1 className="text-xl font-bold">نظرسنجی‌ها</h1>
      <Button onClick={() => setEdit({ name: "", reward_points: 0, low_score_threshold: 2, active: true, questions: [{ id: "nps", type: "nps", label: "چقدر ما را به دیگران پیشنهاد می‌دهید؟", required: true }, { id: "csat", type: "csat", label: "رضایت کلی شما؟", required: true }] })}>نظرسنجی جدید</Button></div>
      {edit && <Card className="space-y-3"><Input placeholder="نام" value={edit.name} onChange={(e) => setEdit({ ...edit, name: e.target.value })} />
        {edit.questions.map((q: any, i: number) => <div key={i} className="flex flex-wrap items-center gap-2 rounded border p-2">
          <Select aria-label="نوع پرسش" value={q.type} onChange={(e) => setQ(i, "type", e.target.value)}>{Object.entries(QT).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select>
          <Input className="w-72" placeholder="متن پرسش" value={q.label} onChange={(e) => setQ(i, "label", e.target.value)} />
          {q.type === "single" && <Input className="w-56" placeholder="گزینه‌ها با ویرگول" value={(q.options ?? []).join("،")} onChange={(e) => setQ(i, "options", e.target.value.split(/[,،]/).map((s) => s.trim()).filter(Boolean))} />}
          <label className="text-sm"><input type="checkbox" checked={!!q.required} onChange={(e) => setQ(i, "required", e.target.checked)} /> الزامی</label>
          <button className="text-danger" aria-label="حذف" onClick={() => setEdit({ ...edit, questions: edit.questions.filter((_: any, j: number) => j !== i) })}>✕</button></div>)}
        <Button variant="outline" onClick={() => setEdit({ ...edit, questions: [...edit.questions, { id: `q${edit.questions.length + 1}`, type: "text", label: "" }] })}>+ پرسش</Button>
        <div className="flex gap-4 text-sm"><label>امتیاز هدیه باشگاه <input className="w-16 rounded border px-1" type="number" value={edit.reward_points} onChange={(e) => setEdit({ ...edit, reward_points: Number(e.target.value) })} /></label>
          <label>امتیاز ≤ این عدد = ناراضی <input className="w-12 rounded border px-1" type="number" min={0} max={4} value={edit.low_score_threshold} onChange={(e) => setEdit({ ...edit, low_score_threshold: Number(e.target.value) })} /></label></div>
        {err && <p role="alert" className="text-sm text-danger">{err}</p>}
        <div className="flex gap-2"><Button onClick={() => save.mutate(edit)}>ذخیره</Button><Button variant="ghost" onClick={() => setEdit(null)}>انصراف</Button></div></Card>}
      {(list.data ?? []).map((s) => <Card key={s.id} className="flex items-center gap-3 text-sm"><b>{s.name}</b>{s.is_default_csat && <span className="text-xs text-hint">پیش‌فرض رضایت از پشتیبانی</span>}
        <button className="text-brand" onClick={() => setEdit(s)}>ویرایش</button><button className="text-brand" onClick={async () => setRes({ s, r: await api(`/surveys/results?survey_id=${s.id}`) })}>نتایج</button></Card>)}
      {res && <Card className="space-y-2 text-sm"><div className="flex justify-between"><b>{res.s.name}</b><button onClick={() => setRes(null)}>بستن</button></div>
        <p>پاسخ‌ها: <Num>{res.r.responses}</Num><span className="mx-1">|</span>NPS: <Num>{res.r.nps == null ? "—" : faDigits(res.r.nps)}</Num><span className="mx-1">|</span>میانگین رضایت: <Num>{res.r.csat_avg == null ? "—" : faDigits(res.r.csat_avg)}</Num></p>
        <table className="w-full"><thead className="text-right text-xs text-hint"><tr><th>همکار</th><th>میانگین</th><th>پاسخ</th><th>کم‌امتیاز</th></tr></thead><tbody>{res.r.staff.map((x: any) => <tr key={x.user_id} className="border-t"><td>{x.name}</td><td>{faDigits(x.avg)}</td><td>{faDigits(x.count)}</td><td>{faDigits(x.low)}</td></tr>)}</tbody></table></Card>}
    </div>);
}
