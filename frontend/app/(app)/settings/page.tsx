"use client";
// Settings hub: one compact header with search, then each group as a card of rows (no orphan tiles, no empty space).
import Link from "next/link";
import { useState } from "react";
import { ChevronLeft, Settings as SettingsIcon } from "lucide-react";
import { SETTINGS_GROUPS } from "@/components/nav";
import { Empty, SearchInput, cn } from "@/components/ui";
import { faDigits } from "@/lib/fa";

const TONES = ["bg-brand-soft text-brand", "bg-success-soft text-success", "bg-warning-soft text-warning", "bg-info-soft text-info", "bg-danger-soft text-danger", "bg-teal-soft text-teal", "bg-purple-soft text-purple"];

export default function SettingsHub() {
  const [q, setQ] = useState("");
  const term = q.trim();
  const groups = SETTINGS_GROUPS.map((g, idx) => ({ ...g, idx, items: g.items.filter((i) => !term || i.label.includes(term) || i.desc.includes(term)) })).filter((g) => g.items.length);
  const total = SETTINGS_GROUPS.reduce((a, g) => a + g.items.length, 0);
  return (
    <div className="space-y-4">
      <header className="relative overflow-hidden rounded-2xl border border-line bg-gradient-to-bl from-brand-soft via-card to-card p-3 shadow-sm sm:p-4">
        <span aria-hidden className="absolute inset-x-0 top-0 h-1.5 bg-gradient-to-l from-accent via-brand to-teal" />
        <div className="flex flex-wrap items-center gap-3 pt-1">
          <span aria-hidden className="flex h-11 w-11 shrink-0 items-center justify-center rounded-2xl bg-brand text-brand-on shadow-lift sm:h-12 sm:w-12"><SettingsIcon size={20} /></span>
          <div className="min-w-[10rem] flex-1"><h1 className="text-lg font-bold leading-tight sm:text-2xl">تنظیمات</h1>
            <p className="mt-0.5 text-xs text-hint sm:text-sm"><span className="num">{faDigits(total)}</span> بخش در <span className="num">{faDigits(SETTINGS_GROUPS.length)}</span> گروه؛ همه‌چیز از همین‌جا قابل تغییر است.</p></div>
          <SearchInput aria-label="جستجو در تنظیمات" placeholder="جستجو: پیامک، کاربران، باشگاه…" value={q} onChange={(e) => setQ(e.target.value)} onClear={() => setQ("")} className="w-full sm:w-80" autoFocus />
        </div>
      </header>
      {groups.length === 0 ? <Empty title="تنظیمی با این نام پیدا نشد" hint="بخشی از نام را بنویسید؛ مثلاً «پیامک» یا «کاربران»." /> : (
        <div className="columns-1 gap-4 md:columns-2 2xl:columns-3 [&>section]:mb-4">
          {groups.map((g) => (
            <section key={g.label} aria-label={g.label} className="break-inside-avoid overflow-hidden rounded-2xl border border-line bg-card shadow-sm">
              <h2 className="flex items-center gap-2 border-b border-line bg-card2 px-4 py-2.5 text-sm font-extrabold"><span className="h-4 w-1 rounded-full bg-accent" aria-hidden />{g.label}<span className="mr-auto rounded-full bg-card px-2 text-[11px] text-hint num">{faDigits(g.items.length)}</span></h2>
              <ul className="divide-y divide-line">
                {g.items.map((i, k) => (
                  <li key={i.href}><Link href={i.href} className="group flex items-center gap-3 px-3 py-2.5 transition hover:bg-ov">
                    <span className={cn("flex h-9 w-9 shrink-0 items-center justify-center rounded-xl transition group-hover:scale-105", TONES[(g.idx + k) % TONES.length])} aria-hidden><i.icon size={17} /></span>
                    <span className="min-w-0 flex-1 leading-tight"><span className="block text-sm font-bold">{i.label}</span><span className="block truncate text-xs text-hint">{i.desc}</span></span>
                    <ChevronLeft size={16} className="shrink-0 text-hint transition group-hover:-translate-x-0.5 group-hover:text-accent" aria-hidden />
                  </Link></li>))}
              </ul>
            </section>))}
        </div>
      )}
    </div>
  );
}
