"use client";
// Warranty (SPEC 12.4): create a batch of serials, see activation counts, print a QR sheet, void a serial.
import { useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { faDigits } from "@/lib/fa";
import { jDate } from "@/lib/jalali";
import { Button, Card, Input, Num } from "@/components/ui";

export default function Warranty() {
  const qc = useQueryClient();
  const b = useQuery<any[]>({ queryKey: ["wbatches"], queryFn: () => api("/warranty/batches") });
  const [f, setF] = useState({ name: "", count: 50, months: 18 }); const [err, setErr] = useState<string | null>(null);
  const [serials, setSerials] = useState<any[] | null>(null);
  const create = useMutation({ mutationFn: () => api("/warranty/batches", { method: "POST", json: f }), onSuccess: () => { setErr(null); setF({ ...f, name: "" }); qc.invalidateQueries({ queryKey: ["wbatches"] }); }, onError: (e: any) => setErr(e.message) });
  return (
    <div className="space-y-4"><h1 className="text-xl font-bold">گارانتی</h1>
      <Card className="flex flex-wrap items-end gap-2 text-sm">
        <div><label className="block text-xs">نام دسته</label><Input value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></div>
        <div><label className="block text-xs">تعداد (تا ۵٬۰۰۰)</label><Input type="number" className="w-24" value={f.count} onChange={(e) => setF({ ...f, count: Number(e.target.value) })} /></div>
        <div><label className="block text-xs">مدت (ماه)</label><Input type="number" className="w-20" value={f.months} onChange={(e) => setF({ ...f, months: Number(e.target.value) })} /></div>
        <Button disabled={!f.name.trim() || create.isPending} onClick={() => create.mutate()}>ساخت سریال‌ها</Button>{err && <span role="alert" className="text-danger">{err}</span>}</Card>
      {(b.data ?? []).map((x) => <Card key={x.id} className="flex flex-wrap items-center gap-3 text-sm"><b>{x.name}</b><span><Num>{x.count}</Num> سریال<span className="mx-1">|</span><Num>{x.months}</Num> ماه<span className="mx-1">|</span>فعال‌شده <Num>{x.activated}</Num></span><span className="text-xs text-hint">{jDate(x.created_at)}</span>
        <Link className="text-brand" href={`/warranty/print/${x.id}`}>چاپ برگه‌ی QR</Link><button className="text-brand" onClick={async () => setSerials(await api(`/warranty/batches/${x.id}/serials`))}>فهرست سریال‌ها</button></Card>)}
      {serials && <Card className="text-sm"><div className="mb-1 flex justify-between"><b>سریال‌ها</b><button onClick={() => setSerials(null)}>بستن</button></div>
        <div className="grid max-h-80 grid-cols-2 gap-1 overflow-y-auto md:grid-cols-4" dir="ltr">{serials.map((s) => <div key={s.serial} className="font-mono text-xs">{s.serial} {s.status !== "new" && <span className="text-hint">({s.status})</span>}
          {s.status === "new" && <button className="mx-1 text-danger" onClick={async () => { if (confirm(`سریال ${s.serial} باطل شود؟`)) { await api(`/warranty/serials/${s.serial}/void`, { method: "POST" }); setSerials(await api(`/warranty/batches/${(b.data ?? [])[0]?.id}/serials`)); } }}>باطل</button>}</div>)}</div></Card>}
    </div>);
}
