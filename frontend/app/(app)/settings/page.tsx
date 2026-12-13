"use client";
import Link from "next/link";
import { useState } from "react";
import { ArrowLeft, Settings as SettingsIcon } from "lucide-react";
import { SETTINGS_GROUPS } from "@/components/nav";
import { Empty, SearchInput, cn } from "@/components/ui";
import { faDigits } from "@/lib/fa";

const TONES = ["bg-brand-soft text-brand", "bg-success-soft text-success", "bg-warning-soft text-warning", "bg-info-soft text-info", "bg-danger-soft text-danger", "bg-ov12 text-text"];

export default function SettingsHub() {
  const [q, setQ] = useState("");
  const term = q.trim();
  const groups = SETTINGS_GROUPS.map((g, idx) => ({ ...g, idx, items: g.items.filter((i) => !term || i.label.includes(term) || i.desc.includes(term)) })).filter((g) => g.items.length);
  const total = SETTINGS_GROUPS.reduce((a, g) => a + g.items.length, 0);
  return (
    <div className="space-y-8">
      <header className="relative overflow-hidden rounded-2xl border border-line p-6 md:p-10"
        style={{ background: "linear-gradient(135deg, var(--brand-soft) 0%, color-mix(in srgb, var(--accent) 16%, transparent) 100%)" }}>
        <span aria-hidden className="pointer-events-none absolute -left-10 -top-10 h-48 w-48 rounded-full opacity-30 blur-3xl" style={{ background: "var(--accent)" }} />
        <div className="relative max-w-2xl space-y-4">
          <span className="inline-flex items-center gap-2 rounded-full bg-card/70 px-3 py-1 text-xs font-bold text-brand backdrop-blur"><SettingsIcon size={14} aria-hidden /> مدیریت سیستم</span>
          <h1 className="text-3xl font-black leading-tight md:text-4xl">تنظیمات</h1>
          <p className="text-sm leading-7 text-hint md:text-base">کاربران، دسترسی‌ها، پیامک، باشگاه، اتصال‌ها و داده‌ها را از اینجا مدیریت کنید. {faDigits(total)} بخش در {faDigits(SETTINGS_GROUPS.length)} گروه.</p>
          <SearchInput aria-label="جستجو در تنظیمات" placeholder="جستجو در تنظیمات، مثلاً: پیامک، کاربران، باشگاه" value={q} onChange={(e) => setQ(e.target.value)} onClear={() => setQ("")}
            className="max-w-xl [&_input]:min-h-12 [&_input]:rounded-xl [&_input]:bg-card [&_input]:shadow-md" />
        </div>
      </header>

      {groups.length === 0 ? <Empty title="تنظیمی با این نام پیدا نشد" hint="بخشی از نام را بنویسید؛ مثلاً «پیامک» یا «کاربران»." /> : groups.map((g) => (
        <section key={g.label} className="space-y-3" aria-label={g.label}>
          <h2 className="flex items-center gap-2 text-sm font-extrabold text-hint"><span className="h-4 w-1 rounded-full bg-accent" aria-hidden />{g.label}</h2>
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
            {g.items.map((i, k) => (
              <Link key={i.href} href={i.href} className="group relative flex items-start gap-4 overflow-hidden rounded-2xl border border-line bg-card p-4 shadow-sm transition duration-200 hover:-translate-y-0.5 hover:border-accent hover:shadow-md">
                <span className={cn("flex h-12 w-12 shrink-0 items-center justify-center rounded-xl transition group-hover:scale-110", TONES[(g.idx + k) % TONES.length])} aria-hidden><i.icon size={22} /></span>
                <span className="min-w-0 flex-1">
                  <span className="block font-bold">{i.label}</span>
                  <span className="mt-0.5 block text-xs leading-6 text-hint">{i.desc}</span>
                </span>
                <ArrowLeft size={16} className="mt-1 shrink-0 text-hint opacity-0 transition group-hover:-translate-x-1 group-hover:text-accent group-hover:opacity-100" aria-hidden />
              </Link>))}
          </div>
        </section>))}
    </div>
  );
}
