"use client";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import type { ReactNode } from "react";
import { LayoutGrid } from "lucide-react";
import { SETTINGS_GROUPS } from "@/components/nav";
import { HUBS } from "@/components/shell/hubs";
import { cn } from "@/components/ui";
import { faDigits } from "@/lib/fa";

const STANDALONE = HUBS.flatMap((h) => h.tabs.map((t) => t.href)).filter((href) => href.startsWith("/settings/"));
const GROUP_COLORS = ["var(--purple)", "var(--accent)", "var(--accent-2)", "var(--green-deco)", "var(--brand)", "var(--orange)"];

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
          <Link href="/settings" className="flex min-h-10 items-center gap-2 rounded-xl bg-ov px-3 text-sm font-bold text-brand transition hover:bg-brand-soft"><LayoutGrid size={16} aria-hidden /> همه‌ی تنظیمات</Link>
          {SETTINGS_GROUPS.map((g, gi) => (
            <div key={g.label} className="rounded-xl border border-line">
              <div className="flex items-center gap-2 rounded-t-xl px-3 py-2 text-xs font-extrabold" style={{ background: `color-mix(in srgb, ${GROUP_COLORS[gi % GROUP_COLORS.length]} 14%, var(--card))` }}>
                <span className="h-2.5 w-2.5 rounded-full" style={{ background: GROUP_COLORS[gi % GROUP_COLORS.length] }} aria-hidden />{g.label}
                <span className="ms-auto rounded-full bg-card px-2 py-0.5 text-[10px] font-bold text-hint">{faDigits(g.items.length)}</span></div>
              <div className="space-y-0.5 p-1.5">
                {g.items.map((i) => {
                  const on = path.startsWith(i.href);
                  return <Link key={i.href} href={i.href} aria-current={on ? "page" : undefined}
                    className={cn("relative flex min-h-10 items-center gap-2.5 rounded-lg px-2.5 text-sm transition", on ? "bg-brand-soft font-extrabold text-brand shadow-sm" : "font-medium text-text hover:bg-ov")}>
                    {on && <span className="absolute inset-y-2 -right-1.5 w-1 rounded-full bg-accent" aria-hidden />}
                    <span className={cn("flex h-7 w-7 shrink-0 items-center justify-center rounded-md", on ? "bg-accent text-on-accent" : "bg-ov text-hint")}><i.icon size={15} aria-hidden /></span>{i.label}</Link>;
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
