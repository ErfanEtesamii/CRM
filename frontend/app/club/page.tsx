"use client";
// Public member portal (OTP login): card + QR, tier progress, points, wallet, coupons, purchases, referral, profile, rules.
// Uses its own token (never the staff session).
import { Button, Input, JalaliDateInput, ListSkeleton, Num } from "@/components/ui";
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
const box = "rounded-2xl border border-line bg-card p-4 md:p-6";
const row = "flex flex-wrap justify-between gap-x-4 gap-y-1 border-t border-line py-2";
const brandCard = { background: "linear-gradient(120deg, var(--hero-a), var(--hero-b) 55%, var(--hero-c))" };

export default function Portal() {
  const [authed, setAuthed] = useState<boolean | null>(null);
  useEffect(() => { setAuthed(!!get()); }, []);
  if (authed === null) return null;
  return <main className={`club mx-auto space-y-4 p-4 md:py-8 ${authed ? "max-w-md md:max-w-2xl lg:max-w-6xl lg:px-8" : "max-w-md"}`}>{authed ? <Home out={() => { put(null); setAuthed(false); }} /> : <Login done={() => setAuthed(true)} />}</main>;
}

function Login({ done }: { done: () => void }) {
  const [mobile, setMobile] = useState(""); const [code, setCode] = useState(""); const [sent, setSent] = useState(false); const [err, setErr] = useState("");
  async function send() { setErr(""); try { await call("/otp", { method: "POST", json: { mobile } }); setSent(true); } catch (e: any) { setErr(e.message); } }
  async function login() { setErr(""); try { const r = await call("/login", { method: "POST", json: { mobile, code } }); put(r.token); done(); } catch (e: any) { setErr(e.message); } }
  return (
    <div className={`${box} space-y-4`}><h1 className="font-bold">باشگاه مشتریان فرازهنر</h1>
      <Input aria-label="شماره موبایل" dir="ltr" inputMode="tel" placeholder="09…" className="w-full" value={mobile} onChange={(e) => setMobile(e.target.value)} />
      {sent && <Input aria-label="کد تأیید" dir="ltr" inputMode="numeric" placeholder="کد پیامک‌شده" className="w-full" value={code} onChange={(e) => setCode(e.target.value)} />}
      {err && <p role="alert" className="text-sm text-danger">{err}</p>}
      {sent ? <Button size="lg" className="w-full" onClick={login}>ورود</Button> : <Button size="lg" className="w-full" disabled={!mobile} onClick={send}>دریافت کد</Button>}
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
  return (<div className="grid grid-cols-12 items-start gap-4 lg:gap-6">
    {/* the membership card leads the page */}
    <section className="col-span-12 flex items-center gap-4 rounded-2xl p-6 text-rail-fg md:p-8" style={{ ...brandCard, boxShadow: "var(--ds-elev-3)", borderBottom: `4px solid ${m.tier.color ?? "var(--hero-alert)"}` }}>
      <div className="min-w-0 flex-1 space-y-2"><div className="text-sm">{m.first_name} {m.last_name}</div><h1>{m.tier.name}</h1><div dir="ltr" className="text-right font-bold tracking-widest">{m.member_no}</div>
        {nt && <p className="text-sm">تا سطح «{nt.name}» {money(nt.remaining_rials)} مانده است.</p>}</div>
      {qr && <img src={qr} alt="QR شماره عضویت" width={112} height={112} className="h-24 w-24 shrink-0 rounded-lg md:h-28 md:w-28" />}</section>

    <dl className="col-span-12 grid grid-cols-2 gap-4 lg:grid-cols-4 lg:gap-6">
      {[["امتیاز قابل استفاده", faDigits(m.points_available)], ["در انتظار تأیید", faDigits(m.points_pending)], ["انقضا تا ۳۰ روز", faDigits(m.points_expiring_30d)], ["کیف پول", money(m.wallet_balance)]].map(([l, v], i) => (
        <div key={l} className={box}><dt className="text-xs text-hint">{l}</dt><dd className={`mt-2 text-xl font-bold ${i === 0 ? "text-brand" : ""}`}>{v}</dd></div>))}
    </dl>

    <div className="col-span-12 space-y-4 lg:col-span-7 lg:space-y-6">
      <section className={box}><h2 className="mb-2">کدهای تخفیف من</h2>{m.coupons.length === 0 ? <p className="text-sm text-hint">کد فعالی ندارید.</p> :
        m.coupons.map((c: any) => <div key={c.code} className={`${row} items-center text-sm`}><b dir="ltr" className="rounded-md border border-dashed border-accent bg-brand-soft px-3 py-1 text-brand">{c.code}</b><span>{c.kind === "percent" ? `${faDigits(c.value)}٪` : money(c.value)} · تا {jDate(c.expires_at)}</span></div>)}</section>
      <section className={box}><h2 className="mb-2">ریز امتیازها</h2>{m.ledger.slice(0, 15).map((r: any, i: number) => <div key={i} className={`${row} text-sm`}><span>{r.label} · {jDate(r.at)}</span><b dir="ltr" className={r.points > 0 ? "text-success" : "text-danger"}>{r.points > 0 ? "+" : ""}{r.points}</b></div>)}</section>
      <section className={box}><h2 className="mb-2">خریدهای من</h2>{buys.length === 0 ? <p className="text-sm text-hint">خریدی ثبت نشده است.</p> :
        buys.map((b, i) => <div key={i} className={`${row} text-sm`}><span>{b.title} · {b.channel}</span><span><Num>{money(b.amount)}</Num> · {jDate(b.at)}</span></div>)}</section>
    </div>

    <div className="col-span-12 space-y-4 lg:col-span-5 lg:space-y-6">
      <section className={`${box} space-y-2`}><h2>دعوت دوستان</h2><p className="text-sm text-hint">با لینک زیر هر دوستی که اولین خریدش را انجام دهد، هر دو امتیاز می‌گیرید.</p><p dir="ltr" className="break-all rounded-lg bg-card2 p-2 text-xs">{m.referral_link}</p>
        <Button variant="secondary" onClick={() => { try { navigator.clipboard.writeText(m.referral_link); setMsg("کپی شد"); } catch {} }}>کپی لینک</Button></section>
      <section className={`${box} space-y-4`}><h2>پروفایل</h2>
        <Input aria-label="نام" className="w-full" placeholder="نام" value={prof.first_name} onChange={(e) => setProf({ ...prof, first_name: e.target.value })} />
        <Input aria-label="نام خانوادگی" className="w-full" placeholder="نام خانوادگی" value={prof.last_name} onChange={(e) => setProf({ ...prof, last_name: e.target.value })} />
        <JalaliDateInput ariaLabel="تاریخ تولد" placeholder="تاریخ تولد" clearable value={prof.birthday ?? ""} onChange={(v) => setProf({ ...prof, birthday: v })} />
        <Button onClick={save}>ذخیره</Button>{msg && <p role="status" className="text-xs text-success">{msg}</p>}</section>
      <section className={`${box} text-sm text-hint`}><h2 className="mb-2 text-text">قوانین باشگاه</h2>
        <p>هر <Num>{money(m.rules.earn_rate)}</Num> خرید = ۱ امتیاز · ارزش هر امتیاز <Num>{money(m.rules.point_value_rials)}</Num> · حداقل مصرف <Num>{faDigits(m.rules.min_redeem_points)}</Num> امتیاز · سقف <Num>{faDigits(m.rules.max_redeem_percent)}٪</Num> سفارش · فعال‌شدن پس از <Num>{faDigits(m.rules.pending_days)}</Num> روز · انقضا <Num>{faDigits(m.rules.expiry_months)}</Num> ماه.</p>
        {m.rules.terms && <p className="mt-2 whitespace-pre-line">{m.rules.terms}</p>}</section>
      <Button variant="ghost" onClick={out}>خروج</Button>
    </div>
  </div>);
}
