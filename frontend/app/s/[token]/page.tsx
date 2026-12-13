"use client";
// Public survey (SPEC 12.2): NPS 0-10, CSAT 1-5 stars, rate-a-colleague, choice and text questions. One answer per link.
import { ListSkeleton } from "@/components/ui";
import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { pcall } from "@/lib/public";
import { faDigits } from "@/lib/fa";

export default function PublicSurvey() {
  const { token } = useParams<{ token: string }>();
  const [s, setS] = useState<any>(null);
  const [a, setA] = useState<Record<string, any>>({});
  const [err, setErr] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);
  useEffect(() => { pcall(`/survey-public/${token}`).then(setS).catch(() => setS({ state: "missing" })); }, [token]);
  if (!s) return <main className="mx-auto max-w-md p-8"><ListSkeleton rows={4} /></main>;
  if (s.state !== "open" || done) {
    const msg = done ?? (s.state === "used" ? s.thank_you || "پاسخ شما قبلاً ثبت شده است. سپاسگزاریم." : s.state === "expired" ? "مهلت این نظرسنجی تمام شده است." : "این پیوند معتبر نیست.");
    return <main className="mx-auto max-w-md p-8 text-center text-lg font-bold" data-testid="survey-done">{msg}</main>;
  }
  const send = async () => {
    setErr(null);
    try { const r = await pcall(`/survey-public/${token}`, { json: { answers: a } }); setDone(r.thank_you || "سپاسگزاریم!"); }
    catch (e: any) { setErr(e.message); }
  };
  const Stars = ({ v, on }: { v?: number; on: (n: number) => void }) => <div className="flex gap-1 text-2xl" role="radiogroup">{[1, 2, 3, 4, 5].map((n) => <button type="button" key={n} aria-label={`${n} ستاره`} onClick={() => on(n)} className={(v ?? 0) >= n ? "text-warning" : "text-hint"}>★</button>)}</div>;
  return (
    <main className="mx-auto max-w-lg space-y-5 p-4" data-testid="public-survey">
      <h1 className="text-xl font-bold">{s.name}</h1>
      {s.questions.map((q: any) => (
        <section key={q.id} className="space-y-2"><p className="text-sm font-medium">{q.label}{q.required && <span className="text-danger"> *</span>}</p>
          {q.type === "nps" && <div className="flex flex-wrap gap-1" dir="ltr">{Array.from({ length: 11 }, (_, n) => <button type="button" key={n} onClick={() => setA({ ...a, [q.id]: n })} className={`h-9 w-9 rounded border text-sm ${a[q.id] === n ? "bg-accent text-on-accent" : ""}`}>{faDigits(n)}</button>)}</div>}
          {q.type === "csat" && <Stars v={a[q.id]} on={(n) => setA({ ...a, [q.id]: n })} />}
          {q.type === "staff" && (q.staff?.length ? q.staff.map((u: any) => <div key={u.id} className="flex items-center gap-3"><span className="w-28 text-sm">{u.name}</span><Stars v={a[q.id]?.rating} on={(n) => setA({ ...a, [q.id]: { user_id: u.id, rating: n } })} /></div>) : <Stars v={a[q.id]?.rating} on={(n) => setA({ ...a, [q.id]: { rating: n } })} />)}
          {q.type === "single" && (q.options ?? []).map((o: string) => <label key={o} className="flex gap-2 text-sm"><input type="radio" name={q.id} checked={a[q.id] === o} onChange={() => setA({ ...a, [q.id]: o })} />{o}</label>)}
          {q.type === "text" && <textarea rows={3} className="w-full rounded-lg border p-2 text-sm" value={a[q.id] ?? ""} onChange={(e) => setA({ ...a, [q.id]: e.target.value })} />}
        </section>))}
      {err && <p role="alert" className="text-sm text-danger">{err}</p>}
      <button onClick={send} className="w-full rounded-lg bg-accent px-4 py-2 font-medium text-on-accent">ثبت نظر</button>
    </main>);
}
