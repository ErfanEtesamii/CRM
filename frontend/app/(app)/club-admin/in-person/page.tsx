"use client";
// In-person purchase screen (SPEC 8.x): mobile → member lookup/create → amount → coupon / points (OTP) → confirm.
import { useState } from "react";
import { api, ApiError } from "@/lib/api";
import { faDigits, money } from "@/lib/fa";
import { Button, Card, Input, Label } from "@/components/ui";

export default function InPerson() {
  const [f, setF] = useState({ mobile: "", first_name: "", last_name: "", amount: "", coupon_code: "", redeem_points: "", otp: "", referral_code: "" });
  const [info, setInfo] = useState<any>(null);
  const [done, setDone] = useState<any>(null);
  const [msg, setMsg] = useState<{ tone: "ok" | "err"; text: string } | null>(null);
  const set = (k: string) => (e: any) => setF({ ...f, [k]: e.target.value });
  const err = (e: unknown) => setMsg({ tone: "err", text: e instanceof ApiError ? e.message : "خطا" });
  async function otp() { setMsg(null); try { const r = await api(`/club/in-person/otp?mobile=${encodeURIComponent(f.mobile)}`, { method: "POST" }); setInfo(r); setMsg({ tone: "ok", text: `کد تأیید برای مشتری پیامک شد. امتیاز قابل استفاده: ${faDigits(r.points_available)}` }); } catch (e) { err(e); } }
  async function check() {
    if (!f.coupon_code) return;
    try { const r = await api("/club/coupons/validate", { method: "POST", json: { code: f.coupon_code, order_total: Number(f.amount) || 0, channel: "in_person" } });
      setMsg({ tone: r.valid ? "ok" : "err", text: r.valid ? `کد معتبر است؛ تخفیف ${money(r.discount, true)}` : r.reason }); } catch (e) { err(e); }
  }
  async function submit() {
    setMsg(null);
    try {
      const r = await api("/club/in-person", { method: "POST", json: { mobile: f.mobile, first_name: f.first_name || null, last_name: f.last_name || null, amount: Number(f.amount),
        coupon_code: f.coupon_code || null, redeem_points: Number(f.redeem_points) || 0, otp: f.otp || null, referral_code: f.referral_code || null } });
      setDone(r);
    } catch (e) { err(e); }
  }
  if (done) return (
    <Card className="max-w-md space-y-2"><h1 className="text-lg font-bold">فروش ثبت شد</h1>
      <p>مبلغ قابل پرداخت: <b>{money(done.payable, true)}</b></p>
      {done.thank_you_coupon && <p>کد تخفیف تشکر به مشتری پیامک شد: <b dir="ltr">{done.thank_you_coupon}</b></p>}
      <Button onClick={() => { setDone(null); setInfo(null); setF({ mobile: "", first_name: "", last_name: "", amount: "", coupon_code: "", redeem_points: "", otp: "", referral_code: "" }); }}>فروش جدید</Button></Card>);
  return (
    <div className="max-w-md space-y-3">
      <h1 className="text-xl font-bold">فروش حضوری باشگاه</h1>
      {msg && <p role={msg.tone === "err" ? "alert" : "status"} className={msg.tone === "err" ? "text-sm text-red-600" : "text-sm text-green-700"}>{msg.text}</p>}
      <div><Label htmlFor="m">موبایل مشتری</Label><Input id="m" dir="ltr" value={f.mobile} onChange={set("mobile")} /></div>
      <div className="flex gap-2"><Input placeholder="نام (برای مشتری جدید)" value={f.first_name} onChange={set("first_name")} /><Input placeholder="نام خانوادگی" value={f.last_name} onChange={set("last_name")} /></div>
      <div><Label htmlFor="a">مبلغ خرید (ریال)</Label><Input id="a" dir="ltr" value={f.amount} onChange={set("amount")} /></div>
      <div className="flex gap-2"><Input placeholder="کد تخفیف" dir="ltr" value={f.coupon_code} onChange={set("coupon_code")} /><Button variant="ghost" onClick={check}>بررسی</Button></div>
      <div className="flex gap-2"><Input placeholder="امتیاز برای مصرف" value={f.redeem_points} onChange={set("redeem_points")} /><Button variant="ghost" onClick={otp} disabled={!f.mobile}>ارسال کد به مشتری</Button></div>
      {info && <Input placeholder="کد تأیید مشتری" dir="ltr" value={f.otp} onChange={set("otp")} />}
      <Input placeholder="کد معرفی (اختیاری)" dir="ltr" value={f.referral_code} onChange={set("referral_code")} />
      <Button disabled={!f.mobile || !f.amount} onClick={submit}>ثبت فروش</Button>
    </div>
  );
}
