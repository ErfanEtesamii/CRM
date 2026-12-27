"use client";
// Caller ID (Didar «کالر آی‌دی»): the phone system calls our webhook on every ring; the matching person's card pops up
// for the extension's user. Managers set it up here; everyone sees the recent calls.
import { useEffect, useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { PhoneCall, PhoneIncoming, PhoneMissed, Plus, RefreshCw, Trash2, UserPlus } from "lucide-react";
import { api } from "@/lib/api";
import { faDigits } from "@/lib/fa";
import { jDateTime } from "@/lib/jalali";
import { useUsers } from "@/lib/pipelines";
import { Badge, Button, Card, Info, Input, ListSkeleton, Num, Select, Switch, useToast } from "@/components/ui";
import { LinkRow } from "./shared";

const STATUS: Record<string, { label: string; tone: "success" | "danger" | "info"; icon: any; cls: string }> = {
  answered: { label: "پاسخ داده شد", tone: "success", icon: PhoneCall, cls: "bg-success-soft text-success" },
  missed: { label: "بی‌پاسخ", tone: "danger", icon: PhoneMissed, cls: "bg-danger-soft text-danger" },
  ringing: { label: "زنگ", tone: "info", icon: PhoneIncoming, cls: "bg-info-soft text-info" },
};

export default function CallsTab() {
  const me = useQuery<any>({ queryKey: ["me"], queryFn: () => api("/auth/me") });
  const canManage = (me.data?.permissions ?? []).includes("acquisition.manage");
  const calls = useQuery<any[]>({ queryKey: ["calls"], queryFn: () => api("/acquisition/calls"), refetchInterval: 20_000 });
  return (
    <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_420px]">
      <Card title="تماس‌های اخیر">
        {calls.isLoading ? <ListSkeleton rows={5} /> : !calls.data?.length ? <p className="py-8 text-center text-sm text-hint">هنوز تماسی ثبت نشده است.</p> : (
          <ul className="divide-y divide-line">
            {calls.data.map((c) => {
              const st = STATUS[c.status] ?? STATUS.ringing; const I = st.icon;
              return (
                <li key={c.id} className="flex flex-wrap items-center gap-3 py-2.5">
                  <span className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-xl ${st.cls}`} aria-hidden><I size={16} /></span>
                  <div className="min-w-0 flex-1 leading-tight">
                    {c.person ? <Link href={`/people/${c.person.id}`} className="font-bold hover:text-brand">{c.person.name}</Link> : c.company ? <Link href={`/companies/${c.company.id}`} className="font-bold hover:text-brand">{c.company.name}</Link> : <span className="font-bold text-hint">ناشناس</span>}
                    <div className="text-[11px] text-hint"><bdi dir="ltr">{faDigits(c.caller)}</bdi>{c.extension && <> <span className="mx-1">|</span> داخلی <Num>{faDigits(c.extension)}</Num></>} <span className="mx-1">|</span> <Num>{jDateTime(c.at)}</Num></div>
                  </div>
                  <Badge tone={st.tone}>{st.label}</Badge>
                  {c.logged ? <Badge tone="neutral">ثبت شد</Badge> : null}
                </li>
              );
            })}
          </ul>
        )}
      </Card>
      {canManage ? <Setup /> : <Card title="راه‌اندازی"><p className="text-sm text-hint">تنظیم اتصال سامانه‌ی تلفن با مدیر سیستم است. وقتی روشن باشد، با هر تماس ورودی پرونده‌ی مشتری روی صفحه‌ی شما باز می‌شود.</p></Card>}
    </div>
  );
}

function Setup() {
  const qc = useQueryClient(); const toast = useToast();
  const s = useQuery<any>({ queryKey: ["telephony"], queryFn: () => api("/acquisition/telephony") });
  const users = useUsers();
  const [v, setV] = useState<any>(null);
  const [rows, setRows] = useState<{ ext: string; user: string }[]>([]);
  const [test, setTest] = useState("09124445566");
  useEffect(() => {
    if (!s.data) return;
    setV({ enabled: s.data.enabled, popup_unmapped: s.data.popup_unmapped, preset: s.data.preset ?? "issabel", dial_url: s.data.dial_url ?? "", dial_method: s.data.dial_method ?? "GET" });
    setRows(Object.entries(s.data.extensions ?? {}).map(([ext, user]) => ({ ext, user: String(user) })));
  }, [s.data]);
  const save = useMutation({
    mutationFn: () => api("/acquisition/telephony", { method: "PUT", json: { ...v, extensions: Object.fromEntries(rows.filter((r) => r.ext && r.user).map((r) => [r.ext, r.user])) } }),
    onSuccess: () => { toast.success("تنظیمات تماس ذخیره شد"); qc.invalidateQueries({ queryKey: ["telephony"] }); qc.invalidateQueries({ queryKey: ["acq-overview"] }); },
    onError: (e: any) => toast.error(e.message),
  });
  const rotate = useMutation({ mutationFn: () => api("/acquisition/telephony/rotate", { method: "POST" }), onSuccess: () => { toast.success("نشانی تازه ساخته شد"); qc.invalidateQueries({ queryKey: ["telephony"] }); } });
  const sim = useMutation({
    mutationFn: () => api("/acquisition/telephony/simulate", { method: "POST", json: { caller: test } }),
    onSuccess: () => { toast.success("تماس آزمایشی ارسال شد"); qc.invalidateQueries({ queryKey: ["calls"] }); qc.invalidateQueries({ queryKey: ["calls-live"] }); },
    onError: (e: any) => toast.error(e.message),
  });
  if (!s.data || !v) return <Card><ListSkeleton rows={4} /></Card>;
  return (
    <Card title="راه‌اندازی کالر آی‌دی" action={<Switch checked={v.enabled} onChange={(x) => setV({ ...v, enabled: x })} label="روشن" />}>
      <div className="space-y-4 text-sm">
        <div>
          <div className="mb-1 font-medium text-hint">سامانه‌ی تلفن</div>
          <div className="grid grid-cols-2 gap-1.5 sm:grid-cols-4">{Object.entries(s.data.presets ?? {}).map(([k, p]: any) => (
            <button key={k} type="button" aria-pressed={v.preset === k} onClick={() => setV({ ...v, preset: k })}
              className={`rounded-xl border-2 px-2 py-1.5 text-xs font-bold transition ${v.preset === k ? "border-accent bg-brand-soft" : "border-line hover:border-accent"}`}>{p.label}</button>))}</div>
          {s.data.presets?.[v.preset] && <p className="mt-1 text-[11px] text-hint" dir="rtl">شماره در پارامتر <code dir="ltr">{s.data.presets[v.preset].caller}</code> و داخلی در <code dir="ltr">{s.data.presets[v.preset].ext}</code> فرستاده شود.</p>}
        </div>
        <div>
          <div className="mb-1 flex items-center gap-1 font-medium text-hint">نشانی وبهوک سامانه‌ی تلفن <Info text="در ایزابل/استریسک یا پنل VoIP، هنگام زنگ خوردن این نشانی را با شماره‌ی تماس‌گیرنده (caller) و داخلی (ext) صدا بزنید. GET و POST هر دو پذیرفته می‌شوند." /></div>
          <LinkRow url={s.data.webhook_url} />
          <div className="mt-1 flex items-center gap-2"><span dir="ltr" className="min-w-0 flex-1 truncate text-[11px] text-hint">{s.data.example_get.replace(/^https?:\/\//, "")}</span>
            <Button size="sm" variant="ghost" loading={rotate.isPending} onClick={() => rotate.mutate()}><RefreshCw size={13} aria-hidden /> نشانی تازه</Button></div>
        </div>
        <div>
          <div className="mb-1 font-medium text-hint">داخلی هر همکار</div>
          <div className="space-y-1.5">
            {rows.map((r, i) => (
              <div key={i} className="flex items-center gap-2">
                <Input aria-label="داخلی" dir="ltr" className="w-20" value={r.ext} onChange={(e) => setRows(rows.map((x, j) => (j === i ? { ...x, ext: e.target.value.replace(/\D/g, "") } : x)))} placeholder="101" />
                <Select aria-label="همکار" className="flex-1" value={r.user} onChange={(e) => setRows(rows.map((x, j) => (j === i ? { ...x, user: e.target.value } : x)))}>
                  <option value="">همکار…</option>{(users.data ?? []).filter((u: any) => !u.deleted_at).map((u: any) => <option key={u.id} value={u.id}>{u.full_name}</option>)}</Select>
                <button aria-label="حذف" onClick={() => setRows(rows.filter((_, j) => j !== i))} className="flex h-8 w-8 items-center justify-center rounded-md text-hint hover:bg-danger-soft hover:text-danger"><Trash2 size={14} /></button>
              </div>
            ))}
            <Button size="sm" variant="ghost" onClick={() => setRows([...rows, { ext: "", user: "" }])}><Plus size={14} aria-hidden /> داخلی</Button>
          </div>
        </div>
        <div>
          <div className="mb-1 flex items-center gap-1 font-medium text-hint">تماس با یک کلیک <Info text="نشانی‌ای که سانترال برای برقراری تماس صدا می‌زند؛ {ext} داخلی همکار و {number} شماره‌ی مشتری است. خالی = دکمه‌ی تماس فقط شماره‌گیر گوشی را باز می‌کند." /></div>
          <div className="flex gap-1.5">
            <Select aria-label="روش" value={v.dial_method} onChange={(e) => setV({ ...v, dial_method: e.target.value })}><option>GET</option><option>POST</option></Select>
            <Input aria-label="نشانی تماس با یک کلیک" dir="ltr" className="flex-1" placeholder="https://pbx.example.com/originate?from={ext}&to={number}" value={v.dial_url} onChange={(e) => setV({ ...v, dial_url: e.target.value })} />
          </div>
        </div>
        <label className="flex items-center gap-2"><Switch checked={v.popup_unmapped} onChange={(x) => setV({ ...v, popup_unmapped: x })} label="نمایش به همه" /> تماس بدون داخلی برای همه نمایش داده شود</label>
        <div className="flex justify-end"><Button loading={save.isPending} onClick={() => save.mutate()}>ذخیره</Button></div>
        <div className="rounded-xl bg-ov p-3">
          <div className="mb-2 flex items-center gap-1 font-medium"><UserPlus size={15} aria-hidden /> آزمایش پاپ‌آپ</div>
          <div className="flex gap-2"><Input aria-label="شماره آزمایشی" dir="ltr" value={test} onChange={(e) => setTest(e.target.value)} /><Button variant="outline" loading={sim.isPending} onClick={() => sim.mutate()} disabled={!s.data.enabled}>آزمایش تماس</Button></div>
          {!s.data.enabled && <p className="mt-1 text-xs text-hint">برای آزمایش اول کالر آی‌دی را روشن و ذخیره کنید.</p>}
        </div>
      </div>
    </Card>
  );
}
