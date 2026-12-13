"use client";
// In-person purchase screen (SPEC 8.x): mobile → member lookup/create → amount → coupon / points (OTP) → confirm.
// Layout: the form (3 numbered steps) on the start side, a live summary on the other; mobile stacks them.
import { useState } from "react";
import Link from "next/link";
import { CheckCircle2, Gift, ReceiptText, ShieldCheck } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import { faDigits, money, toAsciiDigits } from "@/lib/fa";
import { Button, Card, Field, Input, Num } from "@/components/ui";
import { PageHeader } from "@/components/ui/page-header";

const EMPTY = { mobile: "", first_name: "", last_name: "", amount: "", coupon_code: "", redeem_points: "", otp: "", referral_code: "" };
const digits = (v: string) => toAsciiDigits(v).replace(/[^\d]/g, "");
const MOBILE_OK = /^09\d{9}$/;

function Step({ n, title, hint, children }: { n: number; title: string; hint?: string; children: React.ReactNode }) {
  return (
    <section className="space-y-3">
      <div className="flex items-center gap-3"><span className="flex h-7 w-7 items-center justify-center rounded-full bg-accent text-sm font-black text-on-accent" aria-hidden>{faDigits(n)}</span>
        <div><h2 className="font-bold leading-tight">{title}</h2>{hint && <p className="text-xs text-hint">{hint}</p>}</div></div>
      <div className="space-y-3 ps-10">{children}</div>
    </section>
  );
}

export default function InPerson() {
  const [f, setF] = useState(EMPTY);
  const [info, setInfo] = useState<any>(null);            // OTP sent → member info
  const [coupon, setCoupon] = useState<{ ok: boolean; text: string; discount: number } | null>(null);
  const [done, setDone] = useState<any>(null);
  const [msg, setMsg] = useState<{ tone: "ok" | "err"; text: string } | null>(null);
  const [busy, setBusy] = useState<"" | "otp" | "coupon" | "submit">("");
  const set = (k: keyof typeof EMPTY, clean?: (v: string) => string) => (e: any) => {
    const v = clean ? clean(e.target.value) : e.target.value;
    setF((o) => ({ ...o, [k]: v, ...(k === "mobile" ? { otp: "" } : {}) }));
    if (k === "mobile") setInfo(null);
    if (k === "amount" || k === "coupon_code") setCoupon(null);
  };
  const err = (e: unknown) => setMsg({ tone: "err", text: e instanceof ApiError ? e.message : "خطا در ارتباط با سرور" });

  const amount = Number(f.amount) || 0;
  const mobileOk = MOBILE_OK.test(f.mobile);
  const points = Number(f.redeem_points) || 0;
  const discount = coupon?.ok ? coupon.discount : 0;
  const needOtp = points > 0;
  const blocker = !mobileOk ? "شماره موبایل را به‌صورت ۰۹xxxxxxxxx وارد کنید" : amount <= 0 ? "مبلغ خرید را وارد کنید" : needOtp && !info ? "برای مصرف امتیاز ابتدا کد تأیید را برای مشتری بفرستید" : needOtp && !f.otp ? "کد تأییدی که مشتری گرفته را وارد کنید" : "";

  async function sendOtp() {
    setMsg(null); setBusy("otp");
    try { const r = await api(`/club/in-person/otp?mobile=${encodeURIComponent(f.mobile)}`, { method: "POST" }); setInfo(r);
      setMsg({ tone: "ok", text: `کد تأیید برای مشتری پیامک شد. امتیاز قابل استفاده‌ی او: ${faDigits(r.points_available)}` }); } catch (e) { err(e); } finally { setBusy(""); }
  }
  async function check() {
    if (!f.coupon_code) return;
    setMsg(null); setBusy("coupon");
    try { const r = await api("/club/coupons/validate", { method: "POST", json: { code: f.coupon_code, order_total: amount, channel: "in_person" } });
      setCoupon({ ok: !!r.valid, discount: r.valid ? Number(r.discount) || 0 : 0, text: r.valid ? `کد معتبر است؛ تخفیف ${money(r.discount)}` : r.reason }); } catch (e) { err(e); } finally { setBusy(""); }
  }
  async function submit() {
    setMsg(null); setBusy("submit");
    try {
      const r = await api("/club/in-person", { method: "POST", json: { mobile: f.mobile, first_name: f.first_name || null, last_name: f.last_name || null, amount,
        coupon_code: f.coupon_code || null, redeem_points: points, otp: f.otp || null, referral_code: f.referral_code || null } });
      setDone({ ...r, name: [f.first_name, f.last_name].filter(Boolean).join(" "), mobile: f.mobile, total: amount });
    } catch (e) { err(e); } finally { setBusy(""); }
  }
  const reset = () => { setDone(null); setInfo(null); setCoupon(null); setMsg(null); setF(EMPTY); };

  if (done) return (
    <div className="mx-auto max-w-lg space-y-4">
      <Card className="space-y-4 text-center">
        <span className="mx-auto flex h-14 w-14 items-center justify-center rounded-full bg-success-soft text-success" aria-hidden><CheckCircle2 size={30} /></span>
        <h1 className="text-xl font-bold">فروش ثبت شد</h1>
        <dl className="divide-y divide-line rounded-lg bg-ov text-sm">
          <div className="flex justify-between p-3"><dt className="text-hint">مبلغ خرید</dt><dd><Num>{money(done.total)}</Num></dd></div>
          <div className="flex justify-between p-3"><dt className="text-hint">مبلغ قابل پرداخت</dt><dd className="text-lg font-extrabold"><Num>{money(done.payable)}</Num></dd></div>
        </dl>
        {done.thank_you_coupon && <p className="rounded-lg bg-brand-soft p-3 text-sm"><Gift size={16} className="me-1 inline" aria-hidden />کد تخفیف تشکر برای خرید بعدی به مشتری پیامک شد: <b dir="ltr" className="num">{done.thank_you_coupon}</b></p>}
        <Button size="lg" className="w-full" onClick={reset}>ثبت فروش جدید</Button>
        <Link href="/club-admin" className="block text-sm text-brand hover:underline">بازگشت به باشگاه مشتریان</Link>
      </Card>
    </div>);

  return (
    <div className="space-y-4">
      <PageHeader title="فروش حضوری باشگاه" description="خرید حضوری مشتری را ثبت کنید تا عضو باشگاه شود، امتیاز بگیرد یا با کد تخفیف و امتیازش پرداخت کند." />
      {msg && <p role={msg.tone === "err" ? "alert" : "status"} className={`rounded-lg px-4 py-3 text-sm ${msg.tone === "err" ? "bg-danger-soft text-danger" : "bg-success-soft text-success"}`}>{msg.text}</p>}
      <div className="grid items-start gap-5 lg:grid-cols-[minmax(0,1fr)_340px]">
        <Card className="space-y-6">
          <Step n={1} title="مشتری" hint="اگر مشتری عضو نباشد، همین‌جا عضو می‌شود.">
            <Field label="موبایل مشتری" error={f.mobile && !mobileOk ? "شماره باید ۱۱ رقم و با ۰۹ شروع شود" : undefined}>{(a) => <Input {...a} dir="ltr" inputMode="numeric" placeholder="09123456789" maxLength={11} value={f.mobile} onChange={set("mobile", digits)} />}</Field>
            <div className="grid gap-3 sm:grid-cols-2">
              <Field label="نام" hint="فقط برای مشتری جدید">{(a) => <Input {...a} value={f.first_name} onChange={set("first_name")} />}</Field>
              <Field label="نام خانوادگی">{(a) => <Input {...a} value={f.last_name} onChange={set("last_name")} />}</Field>
            </div>
          </Step>
          <Step n={2} title="مبلغ خرید">
            <Field label="مبلغ خرید (ریال)" hint={amount > 0 ? `معادل ${money(amount)}` : "مبلغ را به ریال بنویسید؛ معادل آن زیر کادر دیده می‌شود."}>{(a) => <Input {...a} dir="ltr" inputMode="numeric" value={f.amount ? Number(f.amount).toLocaleString("en-US") : ""} onChange={set("amount", digits)} />}</Field>
          </Step>
          <Step n={3} title="تخفیف و امتیاز" hint="اختیاری">
            <div><div className="flex gap-2"><div className="flex-1"><Field label="کد تخفیف">{(a) => <Input {...a} dir="ltr" value={f.coupon_code} onChange={set("coupon_code", (v) => v.trim().toUpperCase())} />}</Field></div>
              <Button variant="secondary" className="mt-6" loading={busy === "coupon"} disabled={!f.coupon_code || amount <= 0} onClick={check}>بررسی کد</Button></div>
              {coupon && <p role="status" className={`mt-1 text-xs ${coupon.ok ? "text-success" : "text-danger"}`}>{coupon.text}</p>}
              {f.coupon_code && amount <= 0 && <p className="mt-1 text-xs text-hint">برای بررسی کد، اول مبلغ خرید را وارد کنید.</p>}</div>
            <div><div className="flex gap-2"><div className="flex-1"><Field label="امتیاز برای مصرف" hint="مصرف امتیاز با کد تأیید پیامکی مشتری انجام می‌شود.">{(a) => <Input {...a} dir="ltr" inputMode="numeric" value={f.redeem_points} onChange={set("redeem_points", digits)} />}</Field></div>
              <Button variant="secondary" className="mt-6" loading={busy === "otp"} disabled={!mobileOk || !needOtp} onClick={sendOtp}>ارسال کد به مشتری</Button></div></div>
            {info && <Field label="کد تأیید مشتری" hint={`امتیاز قابل استفاده: ${faDigits(info.points_available)}`}>{(a) => <Input {...a} dir="ltr" inputMode="numeric" autoComplete="one-time-code" value={f.otp} onChange={set("otp", digits)} />}</Field>}
            <Field label="کد معرفی (اختیاری)" hint="اگر مشتری را عضوی دیگر معرفی کرده، کد او را بنویسید.">{(a) => <Input {...a} dir="ltr" value={f.referral_code} onChange={set("referral_code", (v) => v.trim().toUpperCase())} />}</Field>
          </Step>
        </Card>

        <aside className="space-y-3 lg:sticky lg:top-20">
          <Card title={<span className="flex items-center gap-2"><ReceiptText size={16} aria-hidden /> خلاصه‌ی فروش</span>}>
            <dl className="space-y-2 text-sm">
              <div className="flex justify-between"><dt className="text-hint">مبلغ خرید</dt><dd><Num>{amount ? money(amount) : "—"}</Num></dd></div>
              <div className="flex justify-between"><dt className="text-hint">تخفیف کد</dt><dd className={discount ? "text-success" : "text-hint"}><Num>{discount ? `− ${money(discount)}` : "—"}</Num></dd></div>
              <div className="flex justify-between"><dt className="text-hint">امتیاز مصرفی</dt><dd><Num>{points ? `${faDigits(points)} امتیاز` : "—"}</Num></dd></div>
              <div className="flex items-center justify-between border-t border-line pt-3"><dt className="font-bold">قابل پرداخت (تقریبی)</dt><dd className="text-lg font-extrabold"><Num>{amount ? money(Math.max(0, amount - discount)) : "—"}</Num></dd></div>
            </dl>
            {points > 0 && <p className="mt-2 text-xs text-hint">تخفیف امتیاز هنگام ثبت از مبلغ بالا کم می‌شود و مبلغ نهایی در صفحه‌ی بعد نمایش داده می‌شود.</p>}
            <Button size="lg" className="mt-4 w-full" loading={busy === "submit"} disabled={!!blocker} onClick={submit}>ثبت فروش</Button>
            {blocker && <p className="mt-2 text-center text-xs text-hint">{blocker}</p>}
          </Card>
          <p className="flex gap-2 rounded-lg bg-ov p-3 text-xs leading-6 text-hint"><ShieldCheck size={16} className="mt-1 shrink-0" aria-hidden />پس از ثبت، امتیاز خرید برای مشتری محاسبه و یک کد تخفیف تشکر برایش پیامک می‌شود.</p>
        </aside>
      </div>
    </div>
  );
}
