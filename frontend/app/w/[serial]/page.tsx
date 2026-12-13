"use client";
// Public warranty page (QR on the product): view status, or activate with an SMS code. Personal data is masked once activated.
import { ListSkeleton } from "@/components/ui";
import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { pcall } from "@/lib/public";
import { faDigits, toAsciiDigits } from "@/lib/fa";

export default function WarrantyPage() {
  const { serial } = useParams<{ serial: string }>();
  const [info, setInfo] = useState<any>(null);
  const [err, setErr] = useState<string | null>(null);
  const [step, setStep] = useState<"form" | "code" | "done">("form");
  const [f, setF] = useState({ first_name: "", last_name: "", mobile: "", city: "", channel: "", code: "", purchase_date: "" });
  const [res, setRes] = useState<any>(null);
  useEffect(() => { pcall(`/warranty-public/${serial}`).then(setInfo).catch((e) => setErr(e.message)); }, [serial]);
  if (err && !info) return <main className="mx-auto max-w-md p-8 text-center" data-testid="warranty-invalid"><h1 className="text-lg font-bold">سریال معتبر نیست</h1><p className="text-sm text-hint">{err}</p></main>;
  if (!info) return <main className="mx-auto max-w-md p-8"><ListSkeleton rows={4} /></main>;
  const set = (k: string, v: string) => setF({ ...f, [k]: v });
  const sendCode = async () => { setErr(null); try { await pcall(`/warranty-public/${serial}/otp`, { json: { mobile: toAsciiDigits(f.mobile) } }); setStep("code"); } catch (e: any) { setErr(e.message); } };
  const activate = async () => { setErr(null); try { setRes(await pcall(`/warranty-public/${serial}/activate`, { json: { ...f, mobile: toAsciiDigits(f.mobile), code: toAsciiDigits(f.code), purchase_date: f.purchase_date || null } })); setStep("done"); } catch (e: any) { setErr(e.message); } };
  const inp = (k: string, label: string, extra: any = {}) => <div><label className="mb-1 block text-sm">{label}</label><input className="w-full rounded-lg border p-2 text-sm" value={(f as any)[k]} onChange={(e) => set(k, e.target.value)} {...extra} /></div>;
  return (
    <main className="mx-auto max-w-md space-y-4 p-4" data-testid="public-warranty">
      <h1 className="text-xl font-bold">گارانتی فرازهنر</h1>
      <p className="text-sm text-hint">سریال: <span dir="ltr" className="font-mono">{info.serial}</span>{info.product ? ` · ${info.product}` : ""} · مدت {faDigits(info.months)} ماه</p>
      {info.state === "activated" && <div className="rounded-xl border bg-success-soft p-3 text-sm" data-testid="warranty-active">این سریال در {info.activated_on} توسط {info.by} ({info.mobile}) فعال شده و تا <b>{info.expires}</b> اعتبار دارد.</div>}
      {step === "done" && res && <div className="rounded-xl border bg-success-soft p-3 text-sm" data-testid="warranty-done">گارانتی شما فعال شد و تا <b>{res.expires}</b> اعتبار دارد.{res.bonus_points > 0 && ` ${faDigits(res.bonus_points)} امتیاز باشگاه هدیه گرفتید.`}</div>}
      {info.state === "new" && step !== "done" && <div className="space-y-3">
        {inp("first_name", "نام")}{inp("last_name", "نام خانوادگی")}{inp("city", "شهر")}
        <div><label className="mb-1 block text-sm">محل خرید</label><select className="w-full rounded-lg border p-2 text-sm" value={f.channel} onChange={(e) => set("channel", e.target.value)}><option value="">انتخاب…</option>{(info.channels ?? []).map((c: string) => <option key={c}>{c}</option>)}</select></div>
        {inp("mobile", "شماره موبایل", { dir: "ltr", inputMode: "tel", disabled: step === "code" })}
        {step === "code" && inp("code", "کد پیامک‌شده", { dir: "ltr", inputMode: "numeric" })}
        {err && <p role="alert" className="text-sm text-danger">{err}</p>}
        {step === "form" ? <button onClick={sendCode} className="w-full rounded-lg bg-accent px-4 py-2 text-on-accent">دریافت کد تأیید</button> : <button onClick={activate} className="w-full rounded-lg bg-accent px-4 py-2 text-on-accent">فعال‌سازی گارانتی</button>}
      </div>}
    </main>);
}
