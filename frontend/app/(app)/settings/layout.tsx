"use client";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import type { ReactNode } from "react";
import { SETTINGS_GROUPS } from "@/components/nav";
import { cn } from "@/components/ui";

const STANDALONE = ["/settings/bots"];

// Sub-navigation for every /settings/* page: a list on desktop, a select on small screens.
export default function SettingsLayout({ children }: { children: ReactNode }) {
  const path = usePathname();
  const router = useRouter();
  // /settings itself is the hub; pages that also have their own entry in the main menu open full-width, without the settings sidebar.
  if (path === "/settings" || STANDALONE.some((p) => path.startsWith(p))) return <>{children}</>;
  const all = SETTINGS_GROUPS.flatMap((g) => g.items);
  return (
    <div className="grid gap-6 lg:grid-cols-[14rem_1fr]">
      <aside className="lg:sticky lg:top-20 lg:self-start">
        <label className="sr-only" htmlFor="settings-select">بخش تنظیمات</label>
        <select id="settings-select" value={all.find((i) => path.startsWith(i.href))?.href ?? ""} onChange={(e) => router.push(e.target.value)}
          className="min-h-11 w-full rounded-md bg-field px-3 text-sm lg:hidden">
          {SETTINGS_GROUPS.map((g) => <optgroup key={g.label} label={g.label}>{g.items.map((i) => <option key={i.href} value={i.href}>{i.label}</option>)}</optgroup>)}
        </select>
        <nav aria-label="بخش‌های تنظیمات" className="hidden space-y-4 lg:block">
          <Link href="/settings" className="block text-sm font-bold text-brand hover:underline">همه‌ی تنظیمات</Link>
          {SETTINGS_GROUPS.map((g) => (
            <div key={g.label}>
              <div className="mb-1 px-2 text-xs font-bold text-hint">{g.label}</div>
              {g.items.map((i) => {
                const on = path.startsWith(i.href);
                return <Link key={i.href} href={i.href} aria-current={on ? "page" : undefined}
                  className={cn("block rounded-md px-3 py-1.5 text-sm", on ? "bg-brand-soft font-bold text-brand" : "text-text hover:bg-ov")}>{i.label}</Link>;
              })}
            </div>
          ))}
        </nav>
      </aside>
      <div className="min-w-0">{children}</div>
    </div>
  );
}
