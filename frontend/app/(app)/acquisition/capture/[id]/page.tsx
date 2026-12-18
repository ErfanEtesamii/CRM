"use client";
// Booth lead capture (Didar «لیدا»): one-hand mobile form, «ثبت و بعدی» keeps the screen ready for the next visitor.
// Booth Wi-Fi is weak: a lead that cannot be sent waits in localStorage and goes with the same client_id later.
import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, CheckCircle2, CloudOff, Flame, Snowflake, Sun } from "lucide-react";
import { api } from "@/lib/api";
import { faDigits, toAsciiDigits } from "@/lib/fa";
import { Button, Card, Input, ListSkeleton, Num, Textarea, cn, useToast } from "@/components/ui";

type Lead = { first_name: string; last_name: string; mobile: string; company: string; city: string; interests: string[]; rating: string; note: string };
const empty = (): Lead => ({ first_name: "", last_name: "", mobile: "", company: "", city: "", interests: [], rating: "warm", note: "" });
const QKEY = "faraz.leadq";
type Q = { eid: string; body: any };
const readQ = (): Q[] => { try { return JSON.parse(localStorage.getItem(QKEY) || "[]"); } catch { return []; } };
const writeQ = (q: Q[]) => { try { localStorage.setItem(QKEY, JSON.stringify(q)); } catch { /* private mode */ } };
const RATES = [
  { key: "hot", label: "داغ", icon: Flame, on: "bg-danger-soft text-danger", off: "text-danger" },
  { key: "warm", label: "گرم", icon: Sun, on: "bg-warning-soft text-warning", off: "text-warning" },
  { key: "cold", label: "سرد", icon: Snowflake, on: "bg-info-soft text-info", off: "text-info" },
];

export default function CapturePage() {
  const { id } = useParams<{ id: string }>();
  const qc = useQueryClient(); const toast = useToast();
  const evs = useQuery<any[]>({ queryKey: ["capture-events"], queryFn: () => api("/acquisition/events") });
  const ev = evs.data?.find((e) => e.id === id);
  const [f, setF] = useState<Lead>(empty());
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [recent, setRecent] = useState<{ name: string; rating: string; queued?: boolean }[]>([]);
  const [pending, setPending] = useState(0);
  const focusFirst = () => document.getElementById("cap-first")?.focus();
  const set = (k: keyof Lead, v: any) => setF((o) => ({ ...o, [k]: v }));

  const flush = useCallback(async () => {
    const keep: Q[] = [];
    for (const it of readQ()) {
      try { await api(`/acquisition/events/${it.eid}/capture`, { method: "POST", json: it.body }); }
      catch (e: any) { if (!e.status || e.status >= 500) keep.push(it); }
    }
    writeQ(keep); setPending(keep.length);
    qc.invalidateQueries({ queryKey: ["capture-events"] });
  }, [qc]);
  useEffect(() => { setPending(readQ().length); flush(); window.addEventListener("online", flush); return () => window.removeEventListener("online", flush); }, [flush]);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault(); setErr(null);
    const name = `${f.first_name} ${f.last_name}`.trim();
    if (!name && !f.mobile) { setErr("دست‌کم نام یا موبایل را بنویسید"); return; }
    const body = { ...f, mobile: toAsciiDigits(f.mobile) || null, client_id: `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 9)}` };
    setBusy(true);
    try {
      await api(`/acquisition/events/${id}/capture`, { method: "POST", json: body });
      setRecent((r) => [{ name: name || f.mobile, rating: f.rating }, ...r].slice(0, 6));
      toast.success("سرنخ ثبت شد");
      qc.invalidateQueries({ queryKey: ["capture-events"] }); qc.invalidateQueries({ queryKey: ["acq-overview"] });
      setF(empty()); focusFirst();
    } catch (ex: any) {
      if (!ex.status) {                                      // offline: keep it and move on to the next visitor
        writeQ([...readQ(), { eid: id, body }]); setPending(readQ().length);
        setRecent((r) => [{ name: name || f.mobile, rating: f.rating, queued: true }, ...r].slice(0, 6));
        setF(empty()); focusFirst();
      } else setErr(ex.message);
    } finally { setBusy(false); }
  };

  if (evs.isLoading) return <Card><ListSkeleton rows={6} /></Card>;
  if (!ev) return <Card><p className="py-8 text-center text-sm text-hint">این رویداد پیدا نشد. <Link href="/acquisition?tab=events" className="text-brand">بازگشت</Link></p></Card>;
  return (
    <div className="mx-auto max-w-xl space-y-3 pb-20">
      <section className="relative overflow-hidden rounded-2xl border border-line bg-gradient-to-bl from-brand-soft via-card to-card p-3 shadow-sm">
        <span aria-hidden className="absolute inset-x-0 top-0 h-1.5 bg-gradient-to-l from-accent via-brand to-teal" />
        <div className="flex items-center gap-2 pt-1">
          <Link href="/acquisition?tab=events" aria-label="بازگشت" className="flex h-9 w-9 items-center justify-center rounded-lg text-hint hover:bg-ov"><ArrowRight size={18} /></Link>
          <div className="min-w-0 flex-1"><h1 className="truncate text-lg font-extrabold">{ev.name}</h1>{ev.place && <p className="truncate text-xs text-hint">{ev.place}</p>}</div>
          <div className="flex gap-1.5 text-center">
            <div className="rounded-xl bg-card px-2.5 py-1 shadow-sm"><div className="num text-lg font-extrabold leading-tight text-success">{faDigits(ev.today)}</div><div className="text-[10px] text-hint">امروز</div></div>
            <div className="rounded-xl bg-card px-2.5 py-1 shadow-sm"><div className="num text-lg font-extrabold leading-tight text-danger">{faDigits(ev.hot)}</div><div className="text-[10px] text-hint">داغ</div></div>
            <div className="rounded-xl bg-card px-2.5 py-1 shadow-sm"><div className="num text-lg font-extrabold leading-tight">{faDigits(ev.leads)}</div><div className="text-[10px] text-hint">کل</div></div>
          </div>
        </div>
      </section>
      {pending > 0 && <div role="status" className="flex items-center gap-2 rounded-xl bg-warning-soft px-3 py-2 text-sm text-warning"><CloudOff size={16} aria-hidden /> <Num>{faDigits(pending)}</Num> سرنخ منتظر اینترنت است و خودکار ارسال می‌شود.</div>}
      <form onSubmit={submit}>
        <Card className="space-y-3">
          <div className="grid grid-cols-2 gap-2">
            <Input id="cap-first" aria-label="نام" placeholder="نام" value={f.first_name} onChange={(e) => set("first_name", e.target.value)} autoFocus />
            <Input aria-label="نام خانوادگی" placeholder="نام خانوادگی" value={f.last_name} onChange={(e) => set("last_name", e.target.value)} />
          </div>
          <Input aria-label="موبایل" placeholder="موبایل ۰۹۱۲…" dir="ltr" inputMode="tel" className="text-center text-base tracking-wider" value={f.mobile} onChange={(e) => set("mobile", e.target.value)} />
          <div className="grid grid-cols-2 gap-2">
            <Input aria-label="شرکت" placeholder="شرکت / سازمان" value={f.company} onChange={(e) => set("company", e.target.value)} />
            <Input aria-label="شهر" placeholder="شهر" value={f.city} onChange={(e) => set("city", e.target.value)} />
          </div>
          <div className="grid grid-cols-3 gap-2" role="radiogroup" aria-label="کیفیت سرنخ">
            {RATES.map((r) => { const on = f.rating === r.key; return (
              <button key={r.key} type="button" role="radio" aria-checked={on} onClick={() => set("rating", r.key)}
                className={cn("flex min-h-12 items-center justify-center gap-1.5 rounded-xl border-2 text-sm font-bold transition", on ? cn(r.on, "border-current shadow-md") : cn("border-line bg-card opacity-80", r.off))}>
                <r.icon size={17} aria-hidden />{r.label}</button>); })}
          </div>
          {ev.interests?.length > 0 && <div className="flex flex-wrap gap-1.5">
            {ev.interests.map((t: string) => { const on = f.interests.includes(t); return (
              <button key={t} type="button" aria-pressed={on} onClick={() => set("interests", on ? f.interests.filter((x) => x !== t) : [...f.interests, t])}
                className={cn("min-h-9 rounded-full border px-3 text-sm transition", on ? "border-accent bg-accent text-on-accent" : "border-line text-hint")}>{t}</button>); })}
          </div>}
          <Textarea aria-label="یادداشت" placeholder="یادداشت (تعداد، زمان خرید…)" rows={2} value={f.note} onChange={(e) => set("note", e.target.value)} />
          {err && <p role="alert" className="text-sm text-danger">{err}</p>}
          <Button type="submit" size="lg" className="w-full" loading={busy}>ثبت و بعدی</Button>
        </Card>
      </form>
      {recent.length > 0 && <Card title="ثبت‌های همین حالا">
        <ul className="space-y-1">{recent.map((r, i) => (
          <li key={i} className="flex items-center gap-2 text-sm">{r.queued ? <CloudOff size={15} className="text-warning" aria-hidden /> : <CheckCircle2 size={15} className="text-success" aria-hidden />}
            <span className="flex-1 truncate">{r.name}</span><span className="text-xs text-hint">{RATES.find((x) => x.key === r.rating)?.label}</span></li>))}</ul>
      </Card>}
    </div>
  );
}
