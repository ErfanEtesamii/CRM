"use client";
import { useState } from "react";
import Link from "next/link";
import { Button, Card, Input, Select, Textarea } from "@/components/ui";
import { faDigits } from "@/lib/fa";
import { Text, Toggle, type Save } from "./shared";

export default function SmsSettings({ s, save }: { s: any; save: Save }) {
  const [c, setC] = useState(s.customer_sms);
  const [e, setE] = useState({ ...s.express, recipients: s.express.recipients.length ? s.express.recipients : [{ phone: "", name: "" }] });
  const set = (patch: any) => setC({ ...c, ...patch });
  const rec = (i: number, key: "phone" | "name", text: string) => setE({ ...e, recipients: e.recipients.map((r: any, j: number) => j === i ? { ...r, [key]: text } : r) });
  return (
    <div className="grid items-start gap-3 lg:grid-cols-2">
      <Card title="پیامک سفارش اکسپرس (به همکاران)" className="space-y-3"
        summary={s.express.recipients.length ? `${faDigits(s.express.recipients.length)} گیرنده، مبدأ ${s.express.origin}` : "گیرنده‌ای تعریف نشده"}>
        <p className="text-xs text-hint">توکن و خط مدیر پیامک را در <Link className="text-brand" href="/api-panel">اتصال‌ها</Link> وارد کنید.</p>
        {e.recipients.map((r: any, i: number) => (
          <div key={i} className="flex gap-2">
            <Input aria-label={`شماره گیرنده اکسپرس ${i + 1}`} dir="ltr" placeholder="09120000000" value={r.phone} onChange={(ev) => rec(i, "phone", ev.target.value)} />
            <Input aria-label={`نام گیرنده اکسپرس ${i + 1}`} placeholder="نام" value={r.name} onChange={(ev) => rec(i, "name", ev.target.value)} />
          </div>
        ))}
        <Button variant="link" onClick={() => setE({ ...e, recipients: [...e.recipients, { phone: "", name: "" }] })}>افزودن گیرنده</Button>
        <div className="grid gap-2 sm:grid-cols-2">
          <Text rtl label="شهر مبدأ" value={e.origin} onChange={(origin) => setE({ ...e, origin })} />
          <Text rtl label="مبدأ اسنپ‌شاپ دوم" value={e.origin_snappshop2} onChange={(v) => setE({ ...e, origin_snappshop2: v })} />
        </div>
        <label className="block text-sm"><span className="mb-1 block font-medium text-hint">متن دلخواه پیامک اکسپرس (خالی یعنی متن اصلی)</span>
          <Textarea className="w-full" rows={4} value={e.template} onChange={(ev) => setE({ ...e, template: ev.target.value })} placeholder={"{seq}. {platform}\n{city}\n{items}"} /></label>
        <p className="text-xs text-hint">متغیرها: <span dir="ltr">{"{seq} {platform} {city} {items}"}</span></p>
        <Button onClick={() => save({ express: e })}>ذخیره</Button>
      </Card>
      <Card title="پیامک ۱ به مشتری (سیم‌کارت شرکت)" className="space-y-3"
        summary={!s.customer_sms.enabled ? "خاموش" : `روشن، ${s.customer_sms.mode === "auto" ? "خودکار" : "دستی"}${s.customer_sms.dry_run ? "، آزمایشی" : ""}`}>
        <Toggle label="فعال" hint="تا وقتی سرویس قدیمی روی سرور روشن است فعال نکنید تا مشتری دو پیامک نگیرد." checked={c.enabled} onChange={(enabled) => set({ enabled })} />
        <Toggle label="آزمایشی (بدون ارسال واقعی)" checked={c.dry_run} onChange={(dry_run) => set({ dry_run })} />
        <Toggle label="تأیید پیش از ارسال دستی" checked={c.confirm} onChange={(confirm) => set({ confirm })} />
        <div className="grid gap-2 sm:grid-cols-2">
          <label className="block text-sm"><span className="mb-1 block font-medium text-hint">روش</span><Select className="w-full" value={c.mode} onChange={(ev) => set({ mode: ev.target.value })}><option value="manual">دستی از داخل ربات</option><option value="auto">خودکار</option></Select></label>
          <label className="block text-sm"><span className="mb-1 block font-medium text-hint">مسیر گوشی</span><Select className="w-full" value={c.route_mode} onChange={(ev) => set({ route_mode: ev.target.value })}><option value="cloud">فقط ابری</option><option value="local">محلی ثابت و ابری</option><option value="ask">پرسیدن آی‌پی گوشی</option></Select></label>
          <Text label="تأخیر (ساعت)" value={c.delay_hours} onChange={(delay_hours) => set({ delay_hours })} />
          <Text label="سقف روزانه" value={c.daily_cap} onChange={(daily_cap) => set({ daily_cap })} />
          <Text label="شروع ساعت سکوت" value={c.quiet_start} onChange={(quiet_start) => set({ quiet_start })} />
          <Text label="پایان ساعت سکوت" value={c.quiet_end} onChange={(quiet_end) => set({ quiet_end })} />
          <Text label="شناسه چت اپراتورها (با ویرگول)" value={c.operator_chat_ids} placeholder="123456, bale:123456" onChange={(operator_chat_ids) => set({ operator_chat_ids })} />
          <Text label="شناسه چت مسئول IP گوشی" value={c.ip_chat_id} onChange={(ip_chat_id) => set({ ip_chat_id })} />
          <Text label="شماره‌ی آزمایش" value={c.test_phone} onChange={(test_phone) => set({ test_phone })} />
          <Text label="فقط این منابع (خالی یعنی همه)" value={c.platforms} placeholder="basalam,snappshop" onChange={(platforms) => set({ platforms })} />
        </div>
        <label className="block text-sm"><span className="mb-1 block font-medium text-hint">متن پیامک ۱ (خالی یعنی متن اصلی)</span>
          <Textarea className="w-full" rows={3} value={c.text} onChange={(ev) => set({ text: ev.target.value })} placeholder={"{name} جان سفارشت در فراز هنر ثبت و در حال پردازشه📦\nfarazhonar.com"} /></label>
        <p className="text-xs text-hint"><span dir="ltr">{"{name}"}</span> اسم کوچک مشتری است (اگر نباشد «دوست»).</p>
        <Button onClick={() => { const { hidden_buttons: _, ...body } = c; save({ customer_sms: body }); }}>ذخیره</Button>
        <Link href="/sms/orders" className="block text-sm text-brand">رفتن به پنل ارسال</Link>
      </Card>
    </div>
  );
}
