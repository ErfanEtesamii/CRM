"use client";
// Settings → Billing / Payments (SPEC 6.2.7): legal info, logo and stamp, template editor with live preview,
// default tax, discount approval threshold, accept = won, validity, multi-currency rates, payment reminder
// rules (N days or weeks before due), gateway connection (mock + interface-only real drivers).
import { useEffect, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { api, ApiError, apiBlob, upload } from "@/lib/api";
import { toAsciiDigits } from "@/lib/fa";
import { useBillingSettings } from "@/lib/billing";
import { useUsers } from "@/lib/pipelines";
import { useSmsTemplates } from "@/lib/sms";
import { Button, Input, Label, Select, ListSkeleton } from "@/components/ui";
import { PageHeader } from "@/components/ui/page-header";

const num = (v: any) => Number(toAsciiDigits(String(v ?? "")).replace(/[^\d.]/g, "")) || 0;

export default function BillingSettingsPage() {
  const qc = useQueryClient();
  const q = useBillingSettings();
  const users = useUsers();
  const tpls = useSmsTemplates();
  const [f, setF] = useState<any>(null);
  const [msg, setMsg] = useState<{ tone: "ok" | "err"; text: string } | null>(null);
  const [preview, setPreview] = useState("");
  useEffect(() => { if (q.data && !f) setF({ ...q.data, template_html: q.data.template_html ?? q.data.default_template, rates: q.data.rates ?? {} }); }, [q.data, f]);
  if (!f) return <ListSkeleton rows={6} />;
  const set = (k: string, v: any) => setF({ ...f, [k]: v });
  const text = (k: string, label: string, ltr = false) => <div><Label>{label}</Label><Input value={f[k] ?? ""} dir={ltr ? "ltr" : undefined} onChange={(e) => set(k, e.target.value)} aria-label={label} /></div>;
  async function save() {
    setMsg(null);
    try {
      const body = { ...f, default_tax_percent: num(f.default_tax_percent), discount_threshold: num(f.discount_threshold), quote_valid_days: num(f.quote_valid_days), reminder_before: num(f.reminder_before),
        template_html: f.template_html === f.default_template ? null : f.template_html, reminder_user_id: f.reminder_user_id || null, gateway_driver: f.gateway_driver || null,
        rates: Object.fromEntries(Object.entries(f.rates).filter(([, v]) => num(v) > 0).map(([k, v]) => [k, num(v)])) };
      delete body.placeholders; delete body.default_template; delete body.has_logo; delete body.has_stamp;
      await api("/billing/settings", { method: "PUT", json: body });
      qc.invalidateQueries({ queryKey: ["billing-settings"] });
      setMsg({ tone: "ok", text: "تنظیمات ذخیره شد" });
    } catch (e) { setMsg({ tone: "err", text: e instanceof ApiError ? e.message : "خطا" }); }
  }
  async function refreshPreview() {
    try { setPreview(await (await apiBlob("/billing/preview", { method: "POST", json: { template_html: f.template_html } })).text()); } catch (e) { setMsg({ tone: "err", text: e instanceof ApiError ? e.message : "خطا" }); }
  }
  async function img(kind: "logo" | "stamp", file?: File) {
    if (!file) return;
    try { await upload(`/billing/image/${kind}`, file); setMsg({ tone: "ok", text: kind === "logo" ? "لوگو بارگذاری شد" : "مهر بارگذاری شد" }); } catch (e) { setMsg({ tone: "err", text: e instanceof ApiError ? e.message : "خطا" }); }
  }
  return (
    <div className="space-y-5 pb-24">
      <PageHeader title="تنظیمات مالی" description="اطلاعات حقوقی فروشنده، قواعد پیش‌فاکتور، یادآوری پرداخت، درگاه و قالب چاپ فاکتور." />
      <section className="space-y-4 rounded-2xl border border-line bg-card p-5 shadow-sm"><h2 className="flex items-center gap-2 text-base font-extrabold before:h-5 before:w-1 before:rounded-full before:bg-accent before:content-['']">اطلاعات حقوقی فروشنده</h2>
        <div className="grid gap-3 md:grid-cols-3">
          {text("seller_name", "نام حقوقی فروشنده")}{text("economic_code", "کد اقتصادی", true)}{text("national_id", "شناسه ملی", true)}
          {text("postal_code", "کد پستی", true)}{text("province", "استان")}{text("city", "شهر")}{text("county", "شهرستان")}{text("phone", "تلفن", true)}{text("fax", "فکس", true)}
          <div className="md:col-span-3">{text("address", "نشانی")}</div>
        </div>
        <div className="flex flex-wrap items-center gap-4 text-sm">
          <label>لوگو <input type="file" accept="image/png,image/jpeg" aria-label="لوگو" onChange={(e) => img("logo", e.target.files?.[0])} /></label>
          <label>مهر و امضا <input type="file" accept="image/png,image/jpeg" aria-label="مهر و امضا" onChange={(e) => img("stamp", e.target.files?.[0])} /></label>
        </div>
      </section>
      <section className="space-y-4 rounded-2xl border border-line bg-card p-5 shadow-sm"><h2 className="flex items-center gap-2 text-base font-extrabold before:h-5 before:w-1 before:rounded-full before:bg-accent before:content-['']">واحد نمایش مبالغ</h2>
        <label className="block text-sm">واحد نمایش روی همه صفحه‌ها (کاریز، لیست‌ها، داشبورد، باشگاه…)
          <Select className="w-44" value={f.display_currency ?? "toman"} onChange={(e) => set("display_currency", e.target.value)} aria-label="واحد نمایش">
            <option value="toman">تومان</option>
            <option value="rial">ریال</option>
          </Select></label>
        <p className="text-xs text-hint">فاکتور و پیش‌فاکتور چاپی مستقل از این تنظیم، با واحد ارز خودشان نمایش داده می‌شوند.</p>
      </section>
      <section className="space-y-4 rounded-2xl border border-line bg-card p-5 shadow-sm"><h2 className="flex items-center gap-2 text-base font-extrabold before:h-5 before:w-1 before:rounded-full before:bg-accent before:content-['']">قواعد پیش‌فاکتور و تخفیف</h2>
        <div className="grid gap-3 md:grid-cols-4">
          {text("default_tax_percent", "مالیات پیش‌فرض ٪")}{text("discount_threshold", "حد تخفیف نیازمند تأیید ٪")}{text("quote_valid_days", "اعتبار پیش‌فاکتور (روز)")}
          <div><Label>اندازه کاغذ</Label><Select className="w-full" value={f.paper} onChange={(e) => set("paper", e.target.value)} aria-label="اندازه کاغذ"><option>A4</option><option>A5</option></Select></div>
        </div>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={f.accept_is_won} onChange={(e) => set("accept_is_won", e.target.checked)} aria-label="پذیرش پیش‌فاکتور یعنی معامله موفق" /> پذیرش پیش‌فاکتور = موفق شدن معامله</label>
        <div><Label>شرایط پیش‌فرض</Label><textarea className="w-full rounded-xl border border-line bg-field p-3 text-sm" rows={2} value={f.default_terms ?? ""} onChange={(e) => set("default_terms", e.target.value)} aria-label="شرایط پیش‌فرض" /></div>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={f.multi_currency} onChange={(e) => set("multi_currency", e.target.checked)} aria-label="چند ارزی" /> فعال‌سازی چند ارزی (نرخ هنگام صدور روی سند ثابت می‌شود)</label>
        {f.multi_currency && <div className="flex gap-2 text-sm">{["USD", "EUR", "AED"].map((c) => <div key={c}><Label>نرخ {c} (ریال)</Label><Input className="w-36" value={f.rates[c] ?? ""} onChange={(e) => set("rates", { ...f.rates, [c]: e.target.value })} aria-label={`نرخ ${c}`} /></div>)}</div>}
      </section>
      <section className="space-y-4 rounded-2xl border border-line bg-card p-5 shadow-sm"><h2 className="flex items-center gap-2 text-base font-extrabold before:h-5 before:w-1 before:rounded-full before:bg-accent before:content-['']">یادآوری پرداخت (اتوماسیون)</h2>
        <div className="flex flex-wrap items-center gap-2 text-sm">
          فعالیت «پیگیری واریزی» را
          <Input className="w-16" value={f.reminder_before} onChange={(e) => set("reminder_before", e.target.value)} aria-label="مقدار یادآوری" />
          <Select value={f.reminder_unit} onChange={(e) => set("reminder_unit", e.target.value)} aria-label="واحد یادآوری"><option value="days">روز</option><option value="weeks">هفته</option></Select>
          قبل از سررسید برای
          <Select value={f.reminder_user_id ?? ""} onChange={(e) => set("reminder_user_id", e.target.value)} aria-label="مسئول پیگیری"><option value="">مسئول معامله</option>{(users.data ?? []).filter((u: any) => !u.deleted_at || u.id === f.reminder_user_id).map((u) => <option key={u.id} value={u.id}>{u.full_name}</option>)}</Select> بساز.
        </div>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={f.reminder_sms_enabled} onChange={(e) => set("reminder_sms_enabled", e.target.checked)} aria-label="ارسال پیامک یادآوری به مشتری" /> پیامک یادآوری هم برای مشتری ارسال شود</label>
        {f.reminder_sms_enabled && (
          <div><Label>پیامک آماده برای یادآوری</Label>
            <Select className="w-full md:w-80" value={f.reminder_sms_template_id ?? ""} onChange={(e) => set("reminder_sms_template_id", e.target.value || null)} aria-label="پیامک یادآوری">
              <option value="">متن پیش‌فرض</option>
              {(tpls.data?.items ?? []).filter((t: any) => t.active).map((t: any) => <option key={t.id} value={t.id}>{t.title}</option>)}
            </Select></div>
        )}
      </section>
      <section className="space-y-4 rounded-2xl border border-line bg-card p-5 shadow-sm"><h2 className="flex items-center gap-2 text-base font-extrabold before:h-5 before:w-1 before:rounded-full before:bg-accent before:content-['']">درگاه پرداخت آنلاین</h2>
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <Select value={f.gateway_driver ?? ""} onChange={(e) => set("gateway_driver", e.target.value)} aria-label="درگاه"><option value="">بدون درگاه</option><option value="mock">درگاه آزمایشی (Mock)</option><option value="zarinpal">زرین‌پال</option><option value="idpay">آیدی‌پی</option></Select>
          {["zarinpal", "idpay"].includes(f.gateway_driver) && <Input className="w-64" dir="ltr" placeholder="کد پذیرنده" value={f.gateway_config?.merchant_id ?? ""} onChange={(e) => set("gateway_config", { ...f.gateway_config, merchant_id: e.target.value })} aria-label="کد پذیرنده درگاه" />}
        </div>
        <p className="text-xs text-hint">کلیدها بعد از ذخیره فقط به‌صورت ماسک‌شده نمایش داده می‌شوند. اتصال واقعی درگاه در بخش استقرار انجام می‌شود.</p>
      </section>
      <section className="space-y-3 rounded-2xl border border-line bg-card p-5 shadow-sm"><h2 className="flex items-center gap-2 text-base font-extrabold before:h-5 before:w-1 before:rounded-full before:bg-accent before:content-['']">قالب چاپ</h2>
        <p className="text-xs text-hint">جایگزین‌ها: {Object.keys(f.placeholders ?? {}).map((k) => `{{${k}}}`).join("  ")}</p>
        <div className="grid gap-3 lg:grid-cols-2">
          <textarea dir="ltr" className="h-96 w-full rounded-xl border border-line bg-field p-3 font-mono text-xs" value={f.template_html ?? ""} onChange={(e) => set("template_html", e.target.value)} aria-label="قالب HTML" />
          <div><Button variant="outline" onClick={refreshPreview}>پیش‌نمایش زنده</Button>
            <iframe title="پیش‌نمایش قالب" srcDoc={preview} sandbox="" className="mt-2 h-96 w-full rounded-xl border border-line bg-card" /></div>
        </div>
        <Button variant="ghost" onClick={() => set("template_html", f.default_template)}>بازگشت به قالب پیش‌فرض</Button>
      </section>
      <div className="fixed inset-x-0 bottom-0 z-20 flex items-center gap-3 border-t border-line bg-card p-3 shadow-pop lg:start-[264px]">
        <Button size="lg" onClick={save}>ذخیره تنظیمات</Button>
        {msg && <p role={msg.tone === "err" ? "alert" : "status"} className={msg.tone === "err" ? "text-sm text-danger" : "text-sm text-success"}>{msg.text}</p>}
      </div>
    </div>
  );
}
