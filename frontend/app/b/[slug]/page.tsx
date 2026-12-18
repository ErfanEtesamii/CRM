"use client";
// Public booking page: the customer picks a day, then a free time, then leaves a name and mobile.
import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { CalendarCheck2, Clock, MapPin, UserRound } from "lucide-react";
import { pcall } from "@/lib/public";
import { faDigits, toAsciiDigits } from "@/lib/fa";
import { ListSkeleton, cn } from "@/components/ui";

export default function BookPage() {
  const { slug } = useParams<{ slug: string }>();
  const [info, setInfo] = useState<any>(null);
  const [err, setErr] = useState<string | null>(null);
  const [day, setDay] = useState(0);
  const [slot, setSlot] = useState<string | null>(null);
  const [f, setF] = useState({ name: "", mobile: "", note: "" });
  const [hp, setHp] = useState("");
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState<any>(null);
  const load = () => pcall(`/acquisition-public/book/${slug}`).then((d) => { setInfo(d); setDay(0); setSlot(null); }).catch((e) => setErr(e.message));
  useEffect(() => { load(); }, [slug]); // eslint-disable-line react-hooks/exhaustive-deps

  if (err && !info) return <Shell><p className="py-10 text-center text-sm text-hint">{err}</p></Shell>;
  if (!info) return <Shell><ListSkeleton rows={5} /></Shell>;
  if (done) return (
    <Shell>
      <div className="space-y-3 py-6 text-center" data-testid="booking-done">
        <span className="mx-auto flex h-14 w-14 items-center justify-center rounded-full bg-success-soft text-success"><CalendarCheck2 size={28} aria-hidden /></span>
        <h2 className="text-lg font-extrabold">جلسه‌ی شما ثبت شد</h2>
        <p className="text-sm">{done.weekday} <span className="num">{done.jalali}</span> ساعت <span className="num font-bold">{done.time}</span></p>
        {done.location && <p className="text-sm text-hint">{done.location}</p>}
        <p className="text-xs text-hint">اگر نیاز به تغییر بود، با ما تماس بگیرید.</p>
      </div>
    </Shell>
  );
  const days: any[] = info.days ?? [];
  const cur = days[day];
  const submit = async (e: React.FormEvent) => {
    e.preventDefault(); if (!slot) return; setBusy(true); setErr(null);
    try { setDone(await pcall(`/acquisition-public/book/${slug}`, { json: { start: slot, name: f.name, mobile: toAsciiDigits(f.mobile), note: f.note || null, website: hp } })); }
    catch (ex: any) { setErr(ex.message); if (ex.status === 409) load(); }
    finally { setBusy(false); }
  };
  return (
    <Shell>
      <header className="space-y-1">
        <div className="text-xs font-bold text-accent">{info.company}</div>
        <h1 className="text-xl font-extrabold">{info.title}</h1>
        <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-hint">
          <span className="inline-flex items-center gap-1"><UserRound size={13} aria-hidden />{info.host}</span>
          <span className="inline-flex items-center gap-1"><Clock size={13} aria-hidden /><span className="num">{faDigits(info.duration_min)}</span> دقیقه</span>
          {info.location && <span className="inline-flex items-center gap-1"><MapPin size={13} aria-hidden />{info.location}</span>}
        </div>
        {info.intro && <p className="pt-1 text-sm leading-7">{info.intro}</p>}
      </header>
      {!days.length ? <p className="rounded-xl bg-ov p-4 text-center text-sm text-hint">فعلاً زمان آزادی نیست؛ لطفاً بعداً سر بزنید یا تماس بگیرید.</p> : <>
        <div className="-mx-1 flex gap-2 overflow-x-auto px-1 pb-1" role="tablist" aria-label="روز">
          {days.map((d, i) => (
            <button key={d.date} role="tab" aria-selected={i === day} onClick={() => { setDay(i); setSlot(null); }}
              className={cn("flex min-w-[76px] shrink-0 flex-col items-center rounded-xl border px-2 py-2 transition", i === day ? "border-accent bg-accent text-on-accent shadow-md" : "border-line bg-card hover:border-accent")}>
              <span className="text-xs">{d.weekday}</span><span className="num text-sm font-extrabold">{d.jalali.slice(5)}</span><span className="text-[10px] opacity-75"><span className="num">{faDigits(d.slots.length)}</span> زمان</span>
            </button>))}
        </div>
        <div className="grid grid-cols-4 gap-2 sm:grid-cols-5">
          {cur?.slots.map((s: any) => (
            <button key={s.start} onClick={() => setSlot(s.start)} aria-pressed={slot === s.start}
              className={cn("num min-h-11 rounded-xl border text-sm font-bold transition", slot === s.start ? "border-brand bg-brand text-brand-on" : "border-line bg-card hover:border-brand")}>{faDigits(s.label)}</button>))}
        </div>
        {slot && <form onSubmit={submit} className="space-y-2 rounded-2xl border border-line bg-card p-3">
          <input aria-hidden tabIndex={-1} autoComplete="off" name="website" value={hp} onChange={(e) => setHp(e.target.value)} style={{ position: "absolute", left: "-9999px", width: 1, height: 1 }} />
          <input required aria-label="نام و نام خانوادگی" placeholder="نام و نام خانوادگی" className="w-full rounded-xl border border-line bg-field p-2.5 text-sm" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} />
          <input required aria-label="موبایل" placeholder="موبایل ۰۹۱۲…" dir="ltr" inputMode="tel" className="w-full rounded-xl border border-line bg-field p-2.5 text-center text-sm" value={f.mobile} onChange={(e) => setF({ ...f, mobile: e.target.value })} />
          <textarea aria-label="توضیح" placeholder="موضوع جلسه (اختیاری)" rows={2} className="w-full rounded-xl border border-line bg-field p-2.5 text-sm" value={f.note} onChange={(e) => setF({ ...f, note: e.target.value })} />
          {err && <p role="alert" className="text-sm text-danger">{err}</p>}
          <button disabled={busy} className="w-full rounded-xl bg-accent py-3 font-bold text-on-accent disabled:opacity-50">{busy ? "در حال ثبت…" : "ثبت جلسه"}</button>
        </form>}
      </>}
    </Shell>
  );
}

function Shell({ children }: { children: React.ReactNode }) {
  return (
    <main className="min-h-screen bg-gradient-to-b from-brand-soft to-transparent px-3 py-6">
      <div className="relative mx-auto max-w-lg space-y-4 overflow-hidden rounded-3xl border border-line bg-card p-4 shadow-lg sm:p-6" data-testid="public-booking">
        <span aria-hidden className="absolute inset-x-0 top-0 h-1.5 bg-gradient-to-l from-accent via-brand to-teal" />
        {children}
      </div>
    </main>
  );
}
