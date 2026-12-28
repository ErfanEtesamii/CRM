"use client";
// Accounting connection (Didar «حسابداری: حسابفا، سپیدار»): Hesabfa gets issued invoices over its API (automatically or
// per invoice), Sepidar gets an import workbook. The send log shows every document and its error, if any.
import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Download, FileSpreadsheet, Landmark, PlugZap, RefreshCw, XCircle } from "lucide-react";
import { api, download } from "@/lib/api";
import { faDigits } from "@/lib/fa";
import { jDateTime } from "@/lib/jalali";
import { Badge, Button, Card, Field, Glance, Input, JalaliDateInput, ListSkeleton, Num, Switch, cn, useToast } from "@/components/ui";

const PROVIDERS = [
  { key: "none", title: "بدون اتصال", desc: "فاکتورها فقط در CRM می‌مانند." },
  { key: "hesabfa", title: "حسابفا", desc: "ارسال مستقیم مشتری و فاکتور با API حسابفا." },
  { key: "sepidar", title: "سپیدار", desc: "خروجی اکسل برای ورود فاکتور فروش در سپیدار." },
];

export default function Accounting() {
  const qc = useQueryClient(); const toast = useToast();
  const q = useQuery<any>({ queryKey: ["accounting"], queryFn: () => api("/acquisition/accounting") });
  const [v, setV] = useState<any>(null);
  const [range, setRange] = useState({ start: "", end: "" });
  useEffect(() => { if (q.data) setV({ provider: q.data.provider, auto_push: q.data.auto_push, api_url: q.data.api_url, api_key: "", login_token: "" }); }, [q.data]);
  const inv = () => { qc.invalidateQueries({ queryKey: ["accounting"] }); qc.invalidateQueries({ queryKey: ["marketplace"] }); };
  const save = useMutation({ mutationFn: () => api("/acquisition/accounting", { method: "PUT", json: { ...v, api_key: v.api_key || null, login_token: v.login_token || null } }), onSuccess: () => { toast.success("تنظیمات حسابداری ذخیره شد"); inv(); }, onError: (e: any) => toast.error(e.message) });
  const test = useMutation({ mutationFn: () => api("/acquisition/accounting/test", { method: "POST" }), onSuccess: (r: any) => { (r.ok ? toast.success : toast.error)(r.message); inv(); }, onError: (e: any) => toast.error(e.message) });
  const retry = useMutation({ mutationFn: (id: string) => api(`/acquisition/accounting/push/${id}`, { method: "POST" }), onSuccess: () => { toast.success("فاکتور ارسال شد"); inv(); }, onError: (e: any) => { toast.error(e.message); inv(); } });
  if (!q.data || !v) return <Card><ListSkeleton rows={6} /></Card>;
  const d = q.data;
  const qs = new URLSearchParams(Object.entries(range).filter(([, x]) => x)).toString();
  return (
    <div className="space-y-4">
      <Glance title="اتصال به حسابداری" icon={Landmark} description="فاکتورهای صادرشده بدون ورود دوباره به نرم‌افزار حسابداری می‌روند."
        groups={[{ tiles: [
          { label: "نرم‌افزار", value: PROVIDERS.find((p) => p.key === d.provider)?.title ?? "—", icon: PlugZap, tone: d.provider === "none" ? "neutral" : "brand" },
          { label: "ارسال‌شده", value: <Num>{faDigits(d.sent)}</Num>, icon: CheckCircle2, tone: "success", zero: !d.sent },
          { label: "خطادار", value: <Num>{faDigits(d.failed)}</Num>, icon: XCircle, tone: "danger", zero: !d.failed },
          { label: "آخرین آزمایش", value: d.last_test ? (d.last_test.ok ? "موفق" : "ناموفق") : "—", hint: d.last_test ? jDateTime(d.last_test.at) : undefined, icon: RefreshCw, tone: d.last_test?.ok ? "success" : "warning", zero: !d.last_test },
        ] }]} />
      <div className="grid items-start gap-3 lg:grid-cols-2">
        <Card title="نرم‌افزار حسابداری" summary={PROVIDERS.find((p) => p.key === d.provider)?.title ?? "انتخاب نشده"}>
          <div className="grid gap-2 sm:grid-cols-3">
            {PROVIDERS.map((p) => (
              <button key={p.key} type="button" aria-pressed={v.provider === p.key} onClick={() => setV({ ...v, provider: p.key })}
                className={cn("rounded-2xl border-2 p-3 text-start transition", v.provider === p.key ? "border-accent bg-brand-soft" : "border-line hover:border-accent")}>
                <b className="block">{p.title}</b><span className="text-xs text-hint">{p.desc}</span>
              </button>))}
          </div>
          {v.provider === "hesabfa" && <div className="mt-4 space-y-3 text-sm">
            <div className="grid gap-3 sm:grid-cols-2">
              <Field label="کلید API" hint={d.has_key ? "ذخیره شده؛ برای تغییر دوباره وارد کنید" : "از حسابفا ← تنظیمات ← API"}>{(p) => <Input {...p} dir="ltr" type="password" autoComplete="off" value={v.api_key} onChange={(e) => setV({ ...v, api_key: e.target.value })} placeholder={d.has_key ? "••••••••" : ""} />}</Field>
              <Field label="توکن ورود (loginToken)" hint={d.has_token ? "ذخیره شده" : undefined}>{(p) => <Input {...p} dir="ltr" type="password" autoComplete="off" value={v.login_token} onChange={(e) => setV({ ...v, login_token: e.target.value })} placeholder={d.has_token ? "••••••••" : ""} />}</Field>
            </div>
            <label className="flex items-center gap-2"><Switch checked={v.auto_push} onChange={(x) => setV({ ...v, auto_push: x })} label="ارسال خودکار" /> ارسال خودکار هر فاکتور، همان لحظه‌ی صدور</label>
          </div>}
          <div className="mt-4 flex justify-end gap-2">
            {v.provider === "hesabfa" && <Button variant="outline" loading={test.isPending} onClick={() => test.mutate()}>آزمایش اتصال</Button>}
            <Button loading={save.isPending} onClick={() => save.mutate()}>ذخیره</Button>
          </div>
        </Card>
        <Card title={<span className="flex items-center gap-2"><FileSpreadsheet size={16} aria-hidden /> خروجی برای سپیدار</span>} summary="دریافت فایل اکسل فاکتورها">
          <p className="mb-3 text-sm text-hint">ردیف‌های فاکتورهای صادرشده با ستون‌های «ورود اطلاعات فاکتور فروش از اکسل» سپیدار. بازه را خالی بگذارید تا همه بیایند.</p>
          <div className="flex flex-wrap items-end gap-2">
            <Field label="از">{() => <JalaliDateInput ariaLabel="از تاریخ" className="w-36" value={range.start} onChange={(x) => setRange({ ...range, start: x })} clearable />}</Field>
            <Field label="تا">{() => <JalaliDateInput ariaLabel="تا تاریخ" className="w-36" value={range.end} onChange={(x) => setRange({ ...range, end: x })} clearable />}</Field>
            <Button onClick={() => download(`/acquisition/accounting/sepidar.xlsx${qs ? `?${qs}` : ""}`, "sepidar-invoices.xlsx")}><Download size={15} aria-hidden /> دریافت اکسل</Button>
          </div>
        </Card>
      </div>
      {d.provider === "hesabfa" && <Card title="سابقه‌ی ارسال">
        {!d.log.length ? <p className="py-6 text-center text-sm text-hint">هنوز فاکتوری ارسال نشده است.</p> : (
          <ul className="divide-y divide-line">{d.log.map((l: any) => (
            <li key={l.id} className="flex flex-wrap items-center gap-3 py-2 text-sm">
              {l.ok ? <CheckCircle2 size={16} className="text-success" aria-hidden /> : <XCircle size={16} className="text-danger" aria-hidden />}
              <a href={`/finance/invoices/${l.invoice_id}`} className="font-bold hover:text-brand">فاکتور <Num>{faDigits(l.number ?? "")}</Num></a>
              <span className="min-w-0 flex-1 truncate text-xs text-hint">{l.ok ? `شماره در حسابفا: ${l.ref ?? "—"}` : l.error}</span>
              <span className="text-xs text-hint"><Num>{jDateTime(l.at)}</Num></span>
              {!l.ok && <Button size="sm" variant="outline" loading={retry.isPending} onClick={() => retry.mutate(l.invoice_id)}>ارسال دوباره</Button>}
            </li>))}</ul>
        )}
      </Card>}
    </div>
  );
}
