"use client";
// Public member portal (OTP login): card + QR, tier progress, points, wallet, coupons, purchases, referral, profile, rules.
// Uses its own token (never the staff session).
import { ListSkeleton, Num } from "@/components/ui";
import { useEffect, useState } from "react";
import QRCode from "qrcode";
import { faDigits, money } from "@/lib/fa";
import { jDate } from "@/lib/jalali";

const KEY = "club.portal.token";
const get = () => { try { return window.localStorage.getItem(KEY); } catch { return null; } };
const put = (v: string | null) => { try { v ? window.localStorage.setItem(KEY, v) : window.localStorage.removeItem(KEY); } catch {} };
async function call(path: string, init: { method?: string; json?: unknown } = {}) {
  const t = get();
  const r = await fetch(`/api/v1/club-portal${path}`, { method: init.method, headers: { ...(t ? { Authorization: `Bearer ${t}` } : {}), ...(init.json ? { "Content-Type": "application/json" } : {}) }, body: init.json ? JSON.stringify(init.json) : undefined });
  const j = await r.json().catch(() => null);
  if (!r.ok) throw Object.assign(new Error(j?.detail?.message || "خطا در ارتباط"), { status: r.status });
  return j;
}
const box = "rounded-2xl border bg-card p-4 shadow-sm";

export default function Portal() {
  const [authed, setAuthed] = useState<boolean | null>(null);
  useEffect(() => { setAuthed(!!get()); }, []);
  if (authed === null) return null;
  return <main className="mx-auto max-w-md space-y-4 p-4">{authed ? <Home out={() => { put(null); setAuthed(false); }} /> : <Login done={() => setAuthed(true)} />}</main>;
}

function Login({ done }: { done: () => void }) {
  const [mobile, setMobile] = useState(""); const [code, setCode] = useState(""); const [sent, setSent] = useState(false); const [err, setErr] = useState("");
  async function send() { setErr(""); try { await call("/otp", { method: "POST", json: { mobile } }); setSent(true); } catch (e: any) { setErr(e.message); } }
  async function login() { setErr(""); try { const r = await call("/login", { method: "POST", json: { mobile, code } }); put(r.token); done(); } catch (e: any) { setErr(e.message); } }
  return (
    <div className={`${box} space-y-3`}><h1 className="text-lg font-bold">باشگاه مشتریان فرازهنر</h1>
      <input aria-label="شماره موبایل" dir="ltr" inputMode="tel" placeholder="09…" className="w-full rounded border p-2" value={mobile} onChange={(e) => setMobile(e.target.value)} />
      {sent && <input aria-label="کد تأیید" dir="ltr" inputMode="numeric" placeholder="کد پیامک‌شده" className="w-full rounded border p-2" value={code} onChange={(e) => setCode(e.target.value)} />}
      {err && <p role="alert" className="text-sm text-danger">{err}</p>}
      {sent ? <button className="w-full rounded bg-accent p-2 text-on-accent" onClick={login}>ورود</button> : <button className="w-full rounded bg-accent p-2 text-on-accent" disabled={!mobile} onClick={send}>دریافت کد</button>}
      {sent && <p className="text-xs text-hint">اگر عضو باشگاه باشید کد برایتان پیامک می‌شود.</p>}</div>);
}

function Home({ out }: { out: () => void }) {
  const [m, setM] = useState<any>(null); const [buys, setBuys] = useState<any[]>([]); const [qr, setQr] = useState(""); const [msg, setMsg] = useState("");
  const [prof, setProf] = useState({ first_name: "", last_name: "", birthday: "" });
  async function load() {
    try { const me = await call("/me"); setM(me); setProf({ first_name: me.first_name ?? "", last_name: me.last_name ?? "", birthday: me.birthday ?? "" }); setBuys(await call("/purchases")); setQr(await QRCode.toDataURL(me.member_no, { margin: 1, width: 160 })); }
    catch (e: any) { if (e.status === 401) out(); }
  }
  useEffect(() => { load(); }, []);
  async function save() { try { await call("/profile", { method: "PUT", json: { first_name: prof.first_name || null, last_name: prof.last_name || null, birthday: prof.birthday || null } }); setMsg("ذخیره شد"); load(); } catch (e: any) { setMsg(e.message); } }
  if (!m) return <ListSkeleton rows={5} />;
  const nt = m.next_tier;
  return (<>
    <section className={`${box} flex items-center gap-4`} style={{ borderColor: m.tier.color ?? undefined }}>
      <div className="flex-1"><div className="text-xs text-hint">{m.first_name} {m.last_name}</div><div className="text-xl font-bold">{m.tier.name}</div><div dir="ltr" className="text-right text-sm">{m.member_no}</div></div>
      {qr && <img src={qr} alt="QR شماره عضویت" width={96} height={96} />}</section>
    {nt && <section className={box}><p className="text-sm">تا سطح «{nt.name}» {money(nt.remaining_rials)} مانده است.</p></section>}
    <section className={`${box} grid grid-cols-2 gap-2 text-sm`}>
      <div>امتیاز قابل استفاده<br /><b className="text-lg">{faDigits(m.points_available)}</b></div><div>در انتظار تأیید<br /><b className="text-lg">{faDigits(m.points_pending)}</b></div>
      <div>انقضا تا ۳۰ روز<br /><b>{faDigits(m.points_expiring_30d)}</b></div><div>کیف پول<br /><b>{money(m.wallet_balance)}</b></div></section>
    <section className={box}><h2 className="mb-1 font-medium">کدهای تخفیف من</h2>{m.coupons.length === 0 ? <p className="text-sm text-hint">کد فعالی ندارید.</p> :
      m.coupons.map((c: any) => <div key={c.code} className="flex justify-between border-t py-1 text-sm"><b dir="ltr">{c.code}</b><span>{c.kind === "percent" ? `${faDigits(c.value)}٪` : money(c.value)} · تا {jDate(c.expires_at)}</span></div>)}</section>
    <section className={box}><h2 className="mb-1 font-medium">ریز امتیازها</h2>{m.ledger.slice(0, 15).map((r: any, i: number) => <div key={i} className="flex justify-between border-t py-1 text-xs"><span>{r.label} · {jDate(r.at)}</span><span dir="ltr">{r.points > 0 ? "+" : ""}{r.points}</span></div>)}</section>
    <section className={box}><h2 className="mb-1 font-medium">خریدهای من</h2>{buys.length === 0 ? <p className="text-sm text-hint">خریدی ثبت نشده است.</p> :
      buys.map((b, i) => <div key={i} className="flex justify-between border-t py-1 text-xs"><span>{b.title} · {b.channel}</span><span><Num>{money(b.amount)}</Num> · {jDate(b.at)}</span></div>)}</section>
    <section className={box}><h2 className="mb-1 font-medium">دعوت دوستان</h2><p className="text-xs text-hint">با لینک زیر هر دوستی که اولین خریدش را انجام دهد، هر دو امتیاز می‌گیرید.</p><p dir="ltr" className="break-all text-xs">{m.referral_link}</p>
      <button className="mt-1 text-sm text-brand" onClick={() => { try { navigator.clipboard.writeText(m.referral_link); setMsg("کپی شد"); } catch {} }}>کپی لینک</button></section>
    <section className={`${box} space-y-2`}><h2 className="font-medium">پروفایل</h2>
      <input aria-label="نام" className="w-full rounded border p-2 text-sm" placeholder="نام" value={prof.first_name} onChange={(e) => setProf({ ...prof, first_name: e.target.value })} />
      <input aria-label="نام خانوادگی" className="w-full rounded border p-2 text-sm" placeholder="نام خانوادگی" value={prof.last_name} onChange={(e) => setProf({ ...prof, last_name: e.target.value })} />
      <input aria-label="تاریخ تولد" type="date" className="w-full rounded border p-2 text-sm" value={prof.birthday} onChange={(e) => setProf({ ...prof, birthday: e.target.value })} />
      <button className="rounded bg-accent px-3 py-1 text-sm text-on-accent" onClick={save}>ذخیره</button>{msg && <p role="status" className="text-xs text-success">{msg}</p>}</section>
    <section className={`${box} text-xs text-hint`}><h2 className="mb-1 text-sm font-medium">قوانین باشگاه</h2>
      <p>هر <Num>{money(m.rules.earn_rate)}</Num> خرید = ۱ امتیاز · ارزش هر امتیاز <Num>{money(m.rules.point_value_rials)}</Num> · حداقل مصرف <Num>{faDigits(m.rules.min_redeem_points)}</Num> امتیاز · سقف <Num>{faDigits(m.rules.max_redeem_percent)}٪</Num> سفارش · فعال‌شدن پس از <Num>{faDigits(m.rules.pending_days)}</Num> روز · انقضا <Num>{faDigits(m.rules.expiry_months)}</Num> ماه.</p>
      {m.rules.terms && <p className="mt-1 whitespace-pre-line">{m.rules.terms}</p>}</section>
    <button className="text-sm text-hint" onClick={out}>خروج</button></>);
}
