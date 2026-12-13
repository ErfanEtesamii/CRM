"use client";
// تب «آموزش»: راهنمای کامل همه‌ی بخش‌ها. محتوا در lib/help-content.ts است.
import { useMemo, useState } from "react";
import Link from "next/link";
import { BarChart3, CalendarCheck, Compass, Gift, Handshake, LifeBuoy, MessageSquare, Settings, ArrowLeft, type LucideIcon } from "lucide-react";
import { faDigits } from "@/lib/fa";
import { QUICK_START, SECTIONS, SHORTCUTS, type HelpItem } from "@/lib/help-content";
import { Card, Kbd, SearchInput } from "@/components/ui";
import { PageHeader } from "@/components/ui/page-header";

const ICONS: Record<string, LucideIcon> = { Compass, CalendarCheck, Handshake, MessageSquare, Gift, BarChart3, Settings, LifeBuoy };
const hit = (it: HelpItem, q: string) => [it.h, it.p, ...(it.steps ?? []), ...(it.tips ?? [])].join(" ").includes(q);

export default function HelpPage() {
  const [q, setQ] = useState("");
  const term = q.trim();
  const sections = useMemo(() => SECTIONS.map((s) => ({ ...s, items: term ? s.items.filter((i) => hit(i, term) || s.title.includes(term)) : s.items })).filter((s) => s.items.length), [term]);

  return (
    <div className="space-y-6">
      <PageHeader title="آموزش" description="راهنمای همه‌ی بخش‌های CRM فرازهنر؛ از ثبت اولین معامله تا خواندن گزارش‌ها و باشگاه مشتریان."
        actions={<SearchInput placeholder="جستجو در آموزش (مثلاً: امتیاز، فاکتور)" aria-label="جستجو در آموزش" value={q} onChange={(e) => setQ(e.target.value)} onClear={() => setQ("")} className="w-72 max-w-full" />} />

      {!term && <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {QUICK_START.map((c) => <Link key={c.title} href={c.href} className="group rounded-xl border border-line bg-card p-4 shadow-sm transition hover:border-accent">
          <div className="flex items-center justify-between font-bold">{c.title}<ArrowLeft size={16} className="text-hint transition group-hover:-translate-x-1 group-hover:text-accent" aria-hidden /></div>
          <p className="mt-1 text-sm leading-6 text-hint">{c.text}</p></Link>)}
      </div>}

      <div className="grid items-start gap-6 lg:grid-cols-[220px_minmax(0,1fr)]">
        <nav aria-label="فهرست آموزش" className="rounded-xl border border-line bg-card p-2 shadow-sm lg:sticky lg:top-20">
          <ul className="flex gap-1 overflow-x-auto lg:flex-col">
            {SECTIONS.map((s) => { const I = ICONS[s.icon] ?? Compass; return (
              <li key={s.id} className="shrink-0"><a href={`#${s.id}`} className="flex min-h-9 items-center gap-2 whitespace-nowrap rounded-md px-3 text-sm text-hint hover:bg-ov hover:text-text"><I size={16} aria-hidden />{s.title}</a></li>); })}
            <li className="shrink-0"><a href="#shortcuts" className="flex min-h-9 items-center gap-2 whitespace-nowrap rounded-md px-3 text-sm text-hint hover:bg-ov hover:text-text"><span className="w-4 text-center" aria-hidden>⌨</span>میانبرها</a></li>
          </ul>
        </nav>

        <div className="space-y-8">
          {sections.length === 0 && <Card><p className="py-6 text-center text-sm text-hint">مطلبی با «{term}» پیدا نشد. کلمه‌ی کوتاه‌تر یا ساده‌تری بنویسید.</p></Card>}
          {sections.map((s) => { const I = ICONS[s.icon] ?? Compass; return (
            <section key={s.id} id={s.id} className="scroll-mt-24 space-y-3">
              <header className="flex items-start gap-3"><span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-brand-soft text-brand" aria-hidden><I size={20} /></span>
                <div><h2 className="text-lg font-extrabold">{s.title}</h2><p className="text-sm leading-6 text-hint">{s.intro}</p></div></header>
              <div className="space-y-3">
                {s.items.map((it) => (
                  <Card key={it.h}>
                    <h3 className="font-bold">{it.h}</h3>
                    <p className="mt-1 text-sm leading-7">{it.p}</p>
                    {it.steps && <ol className="mt-3 space-y-2 text-sm leading-7">{it.steps.map((st, i) => <li key={i} className="flex gap-3"><span className="mt-1 flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-ov12 text-[11px] font-bold">{faDigits(i + 1)}</span><span>{st}</span></li>)}</ol>}
                    {it.tips && <ul className="mt-3 space-y-1.5 rounded-lg bg-brand-soft p-3 text-xs leading-6">{it.tips.map((t, i) => <li key={i}>💡 {t}</li>)}</ul>}
                    {it.link && <Link href={it.link.href} className="mt-3 inline-flex items-center gap-1 text-sm font-medium text-brand hover:underline">{it.link.label}<ArrowLeft size={14} aria-hidden /></Link>}
                  </Card>))}
              </div>
            </section>); })}

          {!term && <section id="shortcuts" className="scroll-mt-24 space-y-3">
            <h2 className="text-lg font-extrabold">میانبرهای صفحه‌کلید</h2>
            <Card><dl className="grid gap-x-8 gap-y-2 text-sm sm:grid-cols-2">{SHORTCUTS.map(([k, v]) => <div key={k} className="flex items-center justify-between gap-3 border-b border-line py-1.5"><dd>{v}</dd><dt><Kbd>{k}</Kbd></dt></div>)}</dl>
              <p className="mt-3 text-xs text-hint">میانبرها وقتی داخل یک کادر نوشتاری هستید کار نمی‌کنند.</p></Card>
          </section>}
        </div>
      </div>
    </div>
  );
}
