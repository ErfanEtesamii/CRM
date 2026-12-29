"use client";
// API panel: every outside service the CRM talks to — marketplaces and the site, SMS, and the order webhook.
import { useState } from "react";
import Link from "next/link";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ChevronDown, MessageSquare, Store } from "lucide-react";
import { api } from "@/lib/api";
import { Badge, Button, Card, Empty, Input, Label, ListSkeleton, Select, Switch, cn, useToast } from "@/components/ui";
import { PageHeader } from "@/components/ui/page-header";

type Field = { key: string; label: string; kind: "secret" | "text" | "unit"; value: string; has_value: boolean };
type Conn = { provider: string; title: string; group: "marketplace" | "sms"; note: string | null; enabled: boolean; missing: string[]; fields: Field[] };

function ConnectionCard({ c, onSaved }: { c: Conn; onSaved: () => void }) {
  const toast = useToast();
  const initial = () => Object.fromEntries(c.fields.map((f) => [f.key, f.value]));
  const [values, setValues] = useState<Record<string, string>>(initial);
  const [enabled, setEnabled] = useState(c.enabled);
  const [busy, setBusy] = useState(false);
  const [open, setOpen] = useState(false);
  const filled = c.fields.some((f) => f.has_value);
  async function save() {
    setBusy(true);
    try {
      await api(`/ordersync/connections/${c.provider}`, { method: "PUT", json: { enabled, config: values } });
      setValues((v) => Object.fromEntries(c.fields.map((f) => [f.key, f.kind === "secret" ? "" : v[f.key]])));
      toast.success("ذخیره شد");
      onSaved();
    } catch (e) { toast.error((e as Error).message); } finally { setBusy(false); }
  }
  return (
    <li className={cn("rounded-lg border border-line bg-gradient-to-l from-[var(--brand-soft)] to-[var(--card)] to-60% px-3 py-1 text-[13px] transition hover:border-[var(--brand)] hover:shadow-md", !c.enabled && !filled && "opacity-70")}>
      <button type="button" aria-expanded={open} onClick={() => setOpen(!open)} className="flex min-h-11 w-full items-center gap-2.5 text-right">
        <span aria-hidden className={cn("flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-card", c.enabled ? "text-success" : "text-hint")}>
          {c.group === "sms" ? <MessageSquare size={14} /> : <Store size={14} />}
        </span>
        <span className="min-w-0 flex-1 leading-5">
          <span className="block truncate font-bold">{c.title}</span>
          {c.enabled && c.missing.length > 0 && <span className="block truncate text-[11px] text-warning">ناقص: {c.missing.join("، ")}</span>}
        </span>
        {c.enabled ? <Badge tone="success">فعال</Badge> : filled ? <span className="text-xs text-hint">خاموش</span> : <Badge tone="neutral">تنظیم‌نشده</Badge>}
        <ChevronDown size={16} aria-hidden className={cn("shrink-0 text-hint transition", open && "rotate-180")} />
      </button>
      {open && (
        <div className="space-y-3 border-t border-line/60 py-3">
          {c.note && <p className="text-xs text-hint">{c.note}</p>}
          <div className="grid gap-2 sm:grid-cols-2">
            {c.fields.map((f) => (
              <div key={f.key}>
                <Label htmlFor={`${c.provider}-${f.key}`}>{f.label}</Label>
                {f.kind === "unit" ? (
                  <Select id={`${c.provider}-${f.key}`} className="w-full" value={values[f.key]} onChange={(e) => setValues({ ...values, [f.key]: e.target.value })}>
                    <option value="rial">ریال</option><option value="toman">تومان</option>
                  </Select>
                ) : (
                  <Input id={`${c.provider}-${f.key}`} dir="ltr" type={f.kind === "secret" ? "password" : "text"} autoComplete="off" value={values[f.key]}
                    placeholder={f.kind === "secret" && f.has_value ? "ثبت شده، برای تغییر بنویسید" : ""} onChange={(e) => setValues({ ...values, [f.key]: e.target.value })} />
                )}
              </div>
            ))}
          </div>
          <div className="flex items-center justify-between gap-3">
            <span className="flex items-center gap-2 text-sm"><Switch label={`فعال‌سازی ${c.title}`} checked={enabled} onChange={setEnabled} />فعال</span>
            <Button onClick={save} loading={busy}>ذخیره</Button>
          </div>
        </div>
      )}
    </li>
  );
}

const SAMPLE = `POST
{
  "source": "myshop",
  "source_label": "فروشگاه من",
  "order_id": "1001",
  "price_unit": "toman",
  "customer": { "name": "نام مشتری", "phone": "09120000000", "city": "تهران", "address": "..." },
  "items": [{ "title": "نام کالا", "sku": "AB-1", "quantity": 1, "unit_price": 250000 }]
}`;

function Webhook() {
  const toast = useToast();
  const qc = useQueryClient();
  const hook = useQuery<{ url: string }>({ queryKey: ["ordersync-webhook"], queryFn: () => api("/ordersync/webhook") });
  return (
    <Card title="وبهوک عمومی سفارش" summary="" tip="هر سایت یا پلتفرم دیگری می‌تواند سفارش را به این نشانی بفرستد تا مثل بقیه‌ی سفارش‌ها ثبت شود.">
      <p className="text-xs text-warning">این نشانی محرمانه است.</p>
      <div dir="ltr" className="select-all break-all rounded-lg bg-ov p-2 font-mono text-xs">{hook.data?.url ?? "…"}</div>
      <div className="flex flex-wrap gap-2">
        <Button variant="outline" onClick={() => navigator.clipboard?.writeText(hook.data?.url ?? "").then(() => toast.success("کپی شد"))}>کپی نشانی</Button>
        <Button variant="ghost" onClick={async () => { if (confirm("نشانی تازه ساخته شود؟ نشانی قبلی از کار می‌افتد.")) { await api("/ordersync/webhook/rotate", { method: "POST" }); qc.invalidateQueries({ queryKey: ["ordersync-webhook"] }); } }}>ساخت نشانی تازه</Button>
      </div>
      <details className="text-sm"><summary className="cursor-pointer text-brand">نمونه‌ی درخواست</summary><pre dir="ltr" className="mt-2 overflow-x-auto rounded-lg bg-ov p-3 text-xs">{SAMPLE}</pre></details>
    </Card>
  );
}

export default function ApiPanel() {
  const qc = useQueryClient();
  const q = useQuery<Conn[]>({ queryKey: ["ordersync-connections"], queryFn: () => api("/ordersync/connections") });
  const header = <PageHeader title="فروشگاه‌ها و کلیدها" description="کلیدهای فروشگاه‌ها و سرویس‌های پیامک را اینجا وارد کنید. «اتوماسیون سفارشات» از همین‌ها استفاده می‌کند." />;
  if (q.error) return <div>{header}<Empty title="دسترسی ندارید" hint={(q.error as Error).message} /></div>;
  if (!q.data) return <div>{header}<ListSkeleton rows={6} /></div>;
  const saved = () => qc.invalidateQueries({ queryKey: ["ordersync-connections"] });
  const group = (g: Conn["group"]) => q.data.filter((c) => c.group === g).map((c) => <ConnectionCard key={c.provider} c={c} onSaved={saved} />);
  return (
    <div className="space-y-6">
      {header}
      <section className="space-y-2"><h2 className="text-base font-extrabold">فروشگاه‌ها و سایت</h2><ul className="space-y-1">{group("marketplace")}</ul></section>
      <section className="space-y-2"><h2 className="flex items-baseline gap-3 text-base font-extrabold">پیامک<Link className="text-xs font-normal text-brand" href="/settings/sms">سرویس‌های دیگر</Link></h2>
        <ul className="space-y-1">{group("sms")}</ul></section>
      <Webhook />
    </div>
  );
}
