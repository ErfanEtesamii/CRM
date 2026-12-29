"use client";
import { PageHeader } from "@/components/ui/page-header";
// Settings hub: one compact header with search, then each group as a card of rows (no orphan tiles, no empty space).
import Link from "next/link";
import { useState } from "react";
import { ChevronLeft, Settings as SettingsIcon } from "lucide-react";
import { SETTINGS_GROUPS } from "@/components/nav";
import { Empty, SearchInput, cn, Tip } from "@/components/ui";
import { faDigits } from "@/lib/fa";

const TONES = ["bg-brand-soft text-brand", "bg-success-soft text-success", "bg-warning-soft text-warning", "bg-info-soft text-info", "bg-danger-soft text-danger", "bg-teal-soft text-teal", "bg-purple-soft text-purple"];

export default function SettingsHub() {
  const [q, setQ] = useState("");
  const term = q.trim();
  const groups = SETTINGS_GROUPS.map((g, idx) => ({ ...g, idx, items: g.items.filter((i) => !term || i.label.includes(term) || i.desc.includes(term)) })).filter((g) => g.items.length);
  return (
    <div className="space-y-4">
      <PageHeader title="تنظیمات" 
        actions={<SearchInput aria-label="جستجو در تنظیمات" placeholder="جستجو" value={q} onChange={(e) => setQ(e.target.value)} onClear={() => setQ("")} className="w-full sm:w-80" />} />
      {groups.length === 0 ? <Empty title="تنظیمی با این نام پیدا نشد" tip="بخشی از نام را بنویسید؛ مثلاً «پیامک» یا «کاربران»." /> : (
        <div className="columns-1 gap-4 md:columns-2 2xl:columns-3 [&>section]:mb-4">
          {groups.map((g) => (
            <section key={g.label} aria-label={g.label} className="break-inside-avoid overflow-hidden rounded-2xl border border-line bg-card shadow-sm">
              <h2 className="flex items-center gap-2 border-b border-line px-4 py-2.5 text-sm font-extrabold">{g.label}</h2>
              <ul className="divide-y divide-line">
                {g.items.map((i, k) => (
                  <li key={i.href}><Link href={i.href} className="group flex items-center gap-3 px-3 py-1.5 transition hover:bg-ov">
                    <span className={"flex h-8 w-8 shrink-0 items-center justify-center text-hint"} aria-hidden><i.icon size={17} /></span>
                    <span className="min-w-0 flex-1 text-sm"><Tip passive text={i.desc}>{i.label}</Tip></span>
                  </Link></li>))}
              </ul>
            </section>))}
        </div>
      )}
    </div>
  );
}
