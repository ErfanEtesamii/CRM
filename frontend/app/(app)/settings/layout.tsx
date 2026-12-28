"use client";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import type { ReactNode } from "react";
import { LayoutGrid } from "lucide-react";
import { SETTINGS_GROUPS } from "@/components/nav";
import { HUBS } from "@/components/shell/hubs";
import { cn } from "@/components/ui";

const STANDALONE = HUBS.flatMap((h) => h.tabs.map((t) => t.href)).filter((href) => href.startsWith("/settings/"));

// Sub-navigation for every /settings/* page: a list on desktop, a select on small screens.
export default function SettingsLayout({ children }: { children: ReactNode }) {
  const path = usePathname();
  const router = useRouter();
  // /settings itself is the hub; pages that belong to their own panel open full-width, without the settings sidebar.
  if (path === "/settings" || STANDALONE.some((p) => path.startsWith(p))) return <>{children}</>;
  const all = SETTINGS_GROUPS.flatMap((g) => g.items);
  return (
    <div className="grid gap-6 lg:grid-cols-[16rem_minmax(0,1fr)]">
      <aside className="lg:sticky lg:top-20 lg:self-start">
        <label className="sr-only" htmlFor="settings-select">بخش تنظیمات</label>
        <select id="settings-select" value={all.find((i) => path.startsWith(i.href))?.href ?? ""} onChange={(e) => router.push(e.target.value)}
          className="min-h-11 w-full rounded-xl border border-line bg-field px-3 text-sm lg:hidden">
          {SETTINGS_GROUPS.map((g) => <optgroup key={g.label} label={g.label}>{g.items.map((i) => <option key={i.href} value={i.href}>{i.label}</option>)}</optgroup>)}
        </select>
        <nav aria-label="بخش‌های تنظیمات" className="hidden max-h-[calc(100vh-7rem)] space-y-3 overflow-y-auto rounded-2xl border border-line bg-card p-3 shadow-sm lg:block">
          <Link href="/settings" className="flex min-h-10 items-center gap-2 rounded-xl px-2.5 text-sm font-bold text-brand transition hover:bg-ov"><LayoutGrid size={16} aria-hidden /> همه‌ی تنظیمات</Link>
          {SETTINGS_GROUPS.map((g) => (
            <div key={g.label}>
              <p className="px-2.5 pb-1 text-xs font-bold text-hint">{g.label}</p>
              <div className="space-y-0.5">
                {g.items.map((i) => {
                  const on = path.startsWith(i.href);
                  return <Link key={i.href} href={i.href} aria-current={on ? "page" : undefined}
                    className={cn("flex min-h-9 items-center rounded-lg px-2.5 text-sm transition", on ? "bg-ov font-bold text-text" : "text-hint hover:bg-ov hover:text-text")}>{i.label}</Link>;
                })}
              </div>
            </div>
          ))}
        </nav>
      </aside>
      <div className="min-w-0">{children}</div>
    </div>
  );
}
