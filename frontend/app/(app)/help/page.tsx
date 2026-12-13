"use client";
// تب «آموزش»: راهنمای کامل همه‌ی بخش‌ها. محتوا در lib/help-content.ts است.
import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { ArrowLeft, BarChart3, BookOpen, CalendarCheck, Compass, Gift, Handshake, Keyboard, Lightbulb, LifeBuoy, MessageSquare, Rocket, Settings, type LucideIcon } from "lucide-react";
import { faDigits } from "@/lib/fa";
import { QUICK_START, SECTIONS, SHORTCUTS, type HelpItem } from "@/lib/help-content";
import { Kbd, SearchInput, cn } from "@/components/ui";

const ICONS: Record<string, LucideIcon> = { Compass, CalendarCheck, Handshake, MessageSquare, Gift, BarChart3, Settings, LifeBuoy };
const TONES = ["bg-brand-soft text-brand", "bg-success-soft text-success", "bg-warning-soft text-warning", "bg-info-soft text-info"];
const hit = (it: HelpItem, q: string) => [it.h, it.p, ...(it.steps ?? []), ...(it.tips ?? [])].join(" ").includes(q);

export default function HelpPage() {
  const [q, setQ] = useState("");
  const [active, setActive] = useState("start");
  const term = q.trim();
  const sections = useMemo(() => SECTIONS.map((s, idx) => ({ ...s, idx, items: term ? s.items.filter((i) => hit(i, term) || s.title.includes(term)) : s.items })).filter((s) => s.items.length), [term]);
  const total = SECTIONS.reduce((a, s) => a + s.items.length, 0);

  useEffect(() => {
    const els = SECTIONS.map((s) => document.getElementById(s.id)).filter(Boolean) as HTMLElement[];
    if (!els.length || typeof IntersectionObserver === "undefined") return;
    const io = new IntersectionObserver((es) => { const v = es.filter((e) => e.isIntersecting).sort((a, b) => a.boundingClientRect.top - b.boundingClientRect.top)[0]; if (v) setActive(v.target.id); }, { rootMargin: "-90px 0px -65% 0px" });
    els.forEach((e) => io.observe(e));
    return () => io.disconnect();
  }, [term]);

  return (
    <div className="space-y-8">
      {/* hero */}
      <header className="relative overflow-hidden rounded-2xl border border-line p-6 md:p-10"
        style={{ background: "linear-gradient(135deg, var(--brand-soft) 0%, color-mix(in srgb, var(--accent) 16%, transparent) 100%)" }}>
        <span aria-hidden className="pointer-events-none absolute -left-10 -top-10 h-48 w-48 rounded-full opacity-30 blur-3xl" style={{ background: "var(--accent)" }} />
        <span aria-hidden className="pointer-events-none absolute -bottom-16 right-1/3 h-48 w-48 rounded-full opacity-20 blur-3xl" style={{ background: "var(--brand)" }} />
        <div className="relative max-w-2xl space-y-4">
          <span className="inline-flex items-center gap-2 rounded-full bg-card/70 px-3 py-1 text-xs font-bold text-brand backdrop-blur"><BookOpen size={14} aria-hidden /> مرکز آموزش CRM فرازهنر</span>
          <h1 className="text-3xl font-black leading-tight md:text-4xl">هر چیزی که برای کار با CRM لازم دارید</h1>
          <p className="text-sm leading-7 text-hint md:text-base">از ثبت اولین معامله تا خواندن گزارش‌ها و راه‌اندازی باشگاه مشتریان؛ قدم‌به‌قدم و به زبان ساده.</p>
          <SearchInput placeholder="جستجو در آموزش، مثلاً: امتیاز، فاکتور، گزارش" aria-label="جستجو در آموزش" value={q} onChange={(e) => setQ(e.target.value)} onClear={() => setQ("")} className="max-w-xl [&_input]:min-h-12 [&_input]:rounded-xl [&_input]:bg-card [&_input]:shadow-md" />
          <div className="flex flex-wrap gap-2 text-xs font-medium">
            {[[`${faDigits(SECTIONS.length)} بخش`, Compass], [`${faDigits(total)} مطلب`, BookOpen], [`${faDigits(SHORTCUTS.length)} میانبر`, Keyboard]].map(([t, I]: any) => <span key={t} className="inline-flex items-center gap-1.5 rounded-full bg-card/70 px-3 py-1 backdrop-blur"><I size={13} aria-hidden />{t}</span>)}
          </div>
        </div>
      </header>

      {!term && <section aria-label="شروع سریع" className="space-y-3">
        <h2 className="flex items-center gap-2 text-lg font-extrabold"><Rocket size={18} className="text-accent" aria-hidden /> شروع سریع</h2>
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          {QUICK_START.map((c, i) => <Link key={c.title} href={c.href} className="group relative overflow-hidden rounded-2xl border border-line bg-card p-5 shadow-sm transition duration-200 hover:-translate-y-1 hover:border-accent hover:shadow-md">
            <span className={cn("mb-3 flex h-10 w-10 items-center justify-center rounded-xl text-lg font-black", TONES[i % 4])} aria-hidden>{faDigits(i + 1)}</span>
            <div className="flex items-center justify-between font-bold">{c.title}<ArrowLeft size={16} className="text-hint transition group-hover:-translate-x-1 group-hover:text-accent" aria-hidden /></div>
            <p className="mt-1 text-sm leading-6 text-hint">{c.text}</p></Link>)}
        </div>
      </section>}

      <div className="grid items-start gap-8 lg:grid-cols-[230px_minmax(0,1fr)]">
        <nav aria-label="فهرست آموزش" className="rounded-2xl border border-line bg-card p-2 shadow-sm lg:sticky lg:top-20">
          <ul className="flex gap-1 overflow-x-auto lg:flex-col">
            {SECTIONS.map((s, i) => { const I = ICONS[s.icon] ?? Compass; const on = active === s.id; return (
              <li key={s.id} className="shrink-0"><a href={`#${s.id}`} onClick={() => setActive(s.id)} aria-current={on ? "true" : undefined}
                className={cn("flex min-h-10 items-center gap-2.5 whitespace-nowrap rounded-xl px-3 text-sm transition", on ? "bg-brand-soft font-bold text-brand" : "text-hint hover:bg-ov hover:text-text")}>
                <span className={cn("flex h-6 w-6 items-center justify-center rounded-lg", TONES[i % 4])}><I size={14} aria-hidden /></span>{s.title}</a></li>); })}
            <li className="shrink-0"><a href="#shortcuts" className="flex min-h-10 items-center gap-2.5 whitespace-nowrap rounded-xl px-3 text-sm text-hint transition hover:bg-ov hover:text-text"><span className="flex h-6 w-6 items-center justify-center rounded-lg bg-ov12"><Keyboard size={14} aria-hidden /></span>میانبرها</a></li>
          </ul>
        </nav>

        <div className="space-y-12">
          {sections.length === 0 && <div className="rounded-2xl border border-dashed border-line p-10 text-center text-sm text-hint">مطلبی با «{term}» پیدا نشد. کلمه‌ی کوتاه‌تر یا ساده‌تری بنویسید.</div>}
          {sections.map((s) => { const I = ICONS[s.icon] ?? Compass; const tone = TONES[s.idx % 4]; return (
            <section key={s.id} id={s.id} className="scroll-mt-24 space-y-4">
              <header className="flex items-center gap-4">
                <span className={cn("flex h-14 w-14 shrink-0 items-center justify-center rounded-2xl shadow-sm", tone)} aria-hidden><I size={26} /></span>
                <div className="min-w-0"><div className="text-xs font-bold text-hint">بخش {faDigits(s.idx + 1)}</div><h2 className="text-xl font-black md:text-2xl">{s.title}</h2></div>
              </header>
              <p className="rounded-xl bg-ov px-4 py-3 text-sm leading-7 text-hint">{s.intro}</p>
              <div className="space-y-4">
                {s.items.map((it) => (
                  <article key={it.h} className="relative overflow-hidden rounded-2xl border border-line bg-card p-5 shadow-sm transition hover:shadow-md md:p-6">
                    <span className="absolute inset-y-0 right-0 w-1.5" style={{ background: "var(--accent)" }} aria-hidden />
                    <h3 className="text-base font-extrabold">{it.h}</h3>
                    <p className="mt-2 text-sm leading-8">{it.p}</p>
                    {it.steps && <ol className="mt-4 space-y-0 text-sm leading-7">
                      {it.steps.map((st, i) => <li key={i} className="relative flex gap-3 pb-4 last:pb-0">
                        {i < it.steps!.length - 1 && <span className="absolute bottom-0 right-[13px] top-7 w-px bg-line" aria-hidden />}
                        <span className="relative z-10 flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-accent text-xs font-black text-on-accent">{faDigits(i + 1)}</span>
                        <span className="pt-0.5">{st}</span></li>)}</ol>}
                    {it.tips && <div className="mt-4 space-y-2 rounded-xl bg-brand-soft p-4">
                      <div className="flex items-center gap-2 text-xs font-extrabold text-brand"><Lightbulb size={14} aria-hidden /> نکته</div>
                      <ul className="space-y-1.5 text-xs leading-6">{it.tips.map((t, i) => <li key={i} className="flex gap-2"><span className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-brand" aria-hidden />{t}</li>)}</ul></div>}
                    {it.link && <Link href={it.link.href} className="mt-4 inline-flex items-center gap-2 rounded-lg bg-accent px-4 py-2 text-sm font-bold text-on-accent transition hover:bg-accent-dark">{it.link.label}<ArrowLeft size={14} aria-hidden /></Link>}
                  </article>))}
              </div>
            </section>); })}

          {!term && <section id="shortcuts" className="scroll-mt-24 space-y-4">
            <header className="flex items-center gap-4"><span className="flex h-14 w-14 items-center justify-center rounded-2xl bg-ov12 shadow-sm" aria-hidden><Keyboard size={26} /></span><h2 className="text-xl font-black md:text-2xl">میانبرهای صفحه‌کلید</h2></header>
            <div className="rounded-2xl border border-line bg-card p-5 shadow-sm"><dl className="grid gap-x-10 gap-y-1 text-sm sm:grid-cols-2">{SHORTCUTS.map(([k, v]) => <div key={k} className="flex items-center justify-between gap-3 border-b border-line py-2.5"><dd>{v}</dd><dt><Kbd>{k}</Kbd></dt></div>)}</dl>
              <p className="mt-3 text-xs text-hint">میانبرها وقتی داخل یک کادر نوشتاری هستید کار نمی‌کنند. کلید ؟ همین فهرست را در هر صفحه باز می‌کند.</p></div>
          </section>}
        </div>
      </div>
    </div>
  );
}
