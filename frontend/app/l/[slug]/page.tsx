"use client";
// Visitor self-registration at an exhibition (QR on the booth): name, mobile and interests, nothing more.
import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { PartyPopper } from "lucide-react";
import { pcall } from "@/lib/public";
import { toAsciiDigits } from "@/lib/fa";
import { ListSkeleton, cn } from "@/components/ui";

export default function LeadPage() {
  const { slug } = useParams<{ slug: string }>();
  const [info, setInfo] = useState<any>(null);
  const [err, setErr] = useState<string | null>(null);
  const [f, setF] = useState({ name: "", mobile: "", company: "", interests: [] as string[] });
  const [hp, setHp] = useState("");
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);
  useEffect(() => { pcall(`/acquisition-public/lead/${slug}`).then(setInfo).catch((e) => setErr(e.message)); }, [slug]);
  const submit = async (e: React.FormEvent) => {
    e.preventDefault(); setBusy(true); setErr(null);
    try { await pcall(`/acquisition-public/lead/${slug}`, { json: { ...f, mobile: toAsciiDigits(f.mobile), company: f.company || null, website: hp } }); setDone(true); }
    catch (ex: any) { setErr(ex.message); } finally { setBusy(false); }
  };
  return (
    <main className="min-h-screen bg-gradient-to-b from-brand-soft to-transparent px-3 py-6">
      <div className="relative mx-auto max-w-md space-y-4 overflow-hidden rounded-3xl border border-line bg-card p-5 shadow-lg" data-testid="public-lead">
        <span aria-hidden className="absolute inset-x-0 top-0 h-1.5 bg-gradient-to-l from-accent via-brand to-teal" />
        {!info ? (err ? <p className="py-10 text-center text-sm text-hint">{err}</p> : <ListSkeleton rows={4} />) : done ? (
          <div className="space-y-2 py-8 text-center">
            <span className="mx-auto flex h-14 w-14 items-center justify-center rounded-full bg-success-soft text-success"><PartyPopper size={28} aria-hidden /></span>
            <h1 className="text-lg font-extrabold">ممنون از بازدیدتان!</h1>
            <p className="text-sm text-hint">همکاران {info.company} به‌زودی با شما تماس می‌گیرند.</p>
          </div>
        ) : (
          <>
            <header><div className="text-xs font-bold text-accent">{info.company}</div><h1 className="text-xl font-extrabold">{info.name}</h1>{info.place && <p className="text-xs text-hint">{info.place}</p>}
              <p className="mt-2 text-sm">برای دریافت کاتالوگ و پیشنهاد ویژه، اطلاعاتتان را ثبت کنید.</p></header>
            <form onSubmit={submit} className="space-y-2">
              <input aria-hidden tabIndex={-1} autoComplete="off" name="website" value={hp} onChange={(e) => setHp(e.target.value)} style={{ position: "absolute", left: "-9999px", width: 1, height: 1 }} />
              <input required aria-label="نام و نام خانوادگی" placeholder="نام و نام خانوادگی" className="w-full rounded-xl border border-line bg-field p-3 text-sm" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} />
              <input required aria-label="موبایل" placeholder="موبایل ۰۹۱۲…" dir="ltr" inputMode="tel" className="w-full rounded-xl border border-line bg-field p-3 text-center text-sm" value={f.mobile} onChange={(e) => setF({ ...f, mobile: e.target.value })} />
              <input aria-label="شرکت" placeholder="شرکت یا سازمان (اختیاری)" className="w-full rounded-xl border border-line bg-field p-3 text-sm" value={f.company} onChange={(e) => setF({ ...f, company: e.target.value })} />
              {info.interests?.length > 0 && <div className="space-y-1.5 pt-1"><div className="text-xs text-hint">به چه چیزی علاقه دارید؟</div><div className="flex flex-wrap gap-1.5">
                {info.interests.map((t: string) => { const on = f.interests.includes(t); return (
                  <button key={t} type="button" aria-pressed={on} onClick={() => setF({ ...f, interests: on ? f.interests.filter((x) => x !== t) : [...f.interests, t] })}
                    className={cn("min-h-9 rounded-full border px-3 text-sm transition", on ? "border-accent bg-accent text-on-accent" : "border-line")}>{t}</button>); })}
              </div></div>}
              {err && <p role="alert" className="text-sm text-danger">{err}</p>}
              <button disabled={busy} className="w-full rounded-xl bg-accent py-3 font-bold text-on-accent disabled:opacity-50">{busy ? "در حال ثبت…" : "ثبت"}</button>
            </form>
          </>
        )}
      </div>
    </main>
  );
}
