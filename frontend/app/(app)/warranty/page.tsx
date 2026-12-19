"use client";
// Warranty (SPEC 12.4): create a batch of serials, see activation counts, print a QR sheet, void a serial.
import { useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ListChecks, Printer, QrCode, ShieldCheck, X } from "lucide-react";
import { api } from "@/lib/api";
import { faDigits } from "@/lib/fa";
import { jDate } from "@/lib/jalali";
import { Button, Card, Empty, Field, Glance, Input, ListSkeleton, Num, Progress } from "@/components/ui";

export default function Warranty() {
  const qc = useQueryClient();
  const b = useQuery<any[]>({ queryKey: ["wbatches"], queryFn: () => api("/warranty/batches") });
  const [f, setF] = useState({ name: "", count: 50, months: 18 }); const [err, setErr] = useState<string | null>(null);
  const [serials, setSerials] = useState<{ batch: string; rows: any[] } | null>(null);
  const create = useMutation({ mutationFn: () => api("/warranty/batches", { method: "POST", json: f }), onSuccess: () => { setErr(null); setF({ ...f, name: "" }); qc.invalidateQueries({ queryKey: ["wbatches"] }); }, onError: (e: any) => setErr(e.message) });
  const open = async (id: string) => setSerials({ batch: id, rows: await api(`/warranty/batches/${id}/serials`) });
  const batches = b.data ?? [];
  const total = batches.reduce((a, x) => a + (x.count || 0), 0), act = batches.reduce((a, x) => a + (x.activated || 0), 0);
  return (
    <div className="space-y-6">
      <Glance title="گارانتی" icon={ShieldCheck} description="سریال یکتا برای هر دسته کالا، برگه‌ی QR برای چاپ و فعال‌سازی مشتری با اسکن."
        groups={batches.length ? [{ tiles: [
          { label: "دسته", value: <Num>{faDigits(batches.length)}</Num>, icon: QrCode, tone: "brand" },
          { label: "سریال", value: <Num>{faDigits(total)}</Num>, icon: ListChecks, tone: "info" },
          { label: "فعال‌شده", value: <Num>{faDigits(act)}</Num>, icon: ShieldCheck, tone: "success", zero: !act },
          { label: "نرخ فعال‌سازی", value: <Num>{`${faDigits(total ? Math.round((act / total) * 100) : 0)}٪`}</Num>, icon: Printer, tone: "warning", zero: !act },
        ] }] : []} />
      <Card title={<span className="flex items-center gap-2"><ShieldCheck size={16} aria-hidden /> ساخت دسته‌ی جدید</span>}>
        <div className="grid items-end gap-3 sm:grid-cols-[1fr_140px_140px_auto]">
          <Field label="نام دسته">{(a) => <Input {...a} placeholder="مثلاً: ساعت مینا، پاییز ۱۴۰۵" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} />}</Field>
          <Field label="تعداد (تا ۵٬۰۰۰)">{(a) => <Input {...a} type="number" dir="ltr" value={f.count} onChange={(e) => setF({ ...f, count: Number(e.target.value) })} />}</Field>
          <Field label="مدت گارانتی (ماه)">{(a) => <Input {...a} type="number" dir="ltr" value={f.months} onChange={(e) => setF({ ...f, months: Number(e.target.value) })} />}</Field>
          <Button size="lg" loading={create.isPending} disabled={!f.name.trim() || create.isPending} onClick={() => create.mutate()}>ساخت سریال‌ها</Button>
        </div>
        {err && <p role="alert" className="mt-2 rounded-lg bg-danger-soft px-3 py-2 text-sm text-danger">{err}</p>}
      </Card>

      {b.isLoading ? <Card><ListSkeleton rows={3} /></Card> : batches.length === 0 ? <Card tone="flat"><Empty icon={<QrCode size={22} />} title="هنوز دسته‌ای نساخته‌اید" hint="از فرم بالا اولین دسته را بسازید؛ سریال‌ها همراه برگه‌ی QR آماده می‌شوند." /></Card> : (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {batches.map((x) => { const pct = x.count ? Math.round((x.activated / x.count) * 100) : 0; return (
            <Card key={x.id} className="space-y-4">
              <div className="flex items-start gap-3"><span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-brand-soft text-brand" aria-hidden><QrCode size={22} /></span>
                <div className="min-w-0"><h3 className="truncate font-extrabold">{x.name}</h3><p className="text-xs text-hint">{jDate(x.created_at)}</p></div></div>
              <dl className="grid grid-cols-3 gap-2 text-center text-xs">
                <div className="rounded-lg bg-ov p-2"><dt className="text-hint">سریال</dt><dd className="mt-0.5 text-base font-extrabold"><Num>{x.count}</Num></dd></div>
                <div className="rounded-lg bg-ov p-2"><dt className="text-hint">مدت (ماه)</dt><dd className="mt-0.5 text-base font-extrabold"><Num>{x.months}</Num></dd></div>
                <div className="rounded-lg bg-success-soft p-2"><dt className="text-hint">فعال‌شده</dt><dd className="mt-0.5 text-base font-extrabold text-success"><Num>{x.activated}</Num></dd></div></dl>
              <div><div className="mb-1 flex justify-between text-xs text-hint"><span>نرخ فعال‌سازی</span><b className="text-text">{faDigits(pct)}٪</b></div><Progress value={pct} tone="success" label="نرخ فعال‌سازی" /></div>
              <div className="flex gap-2">
                <Link href={`/warranty/print/${x.id}`} className="inline-flex min-h-9 flex-1 items-center justify-center gap-2 rounded-md bg-accent px-3 text-sm font-bold text-on-accent hover:bg-accent-dark"><Printer size={15} aria-hidden />چاپ برگه‌ی QR</Link>
                <Button variant="outline" onClick={() => open(x.id)}><ListChecks size={15} aria-hidden />سریال‌ها</Button></div>
            </Card>); })}
        </div>)}

      {serials && <Card title="فهرست سریال‌ها" action={<button aria-label="بستن" onClick={() => setSerials(null)} className="rounded-md p-1.5 text-hint hover:bg-ov"><X size={16} /></button>}>
        <div className="grid max-h-96 grid-cols-2 gap-2 overflow-y-auto md:grid-cols-4" dir="ltr">{serials.rows.map((s) => (
          <div key={s.serial} className="flex items-center justify-between gap-2 rounded-lg border border-line bg-ov px-3 py-2 font-mono text-xs">
            <span>{s.serial}</span>
            {s.status === "new" ? <button className="font-sans text-danger hover:underline" onClick={async () => { if (confirm(`سریال ${s.serial} باطل شود؟`)) { await api(`/warranty/serials/${s.serial}/void`, { method: "POST" }); await open(serials.batch); } }}>باطل</button>
              : <span className="font-sans text-hint">{s.status}</span>}</div>))}</div></Card>}
    </div>);
}
