"use client";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { ChevronDown } from "lucide-react";
import { SETTINGS_GROUPS } from "@/components/nav";
import { hubOf, hubPaths } from "@/components/shell/hubs";
import { Empty, SearchInput, cn } from "@/components/ui";

const under = (path: string, p: string) => path === p || path.startsWith(`${p}/`);

/** Every page that keeps the settings list beside it. */
export const inSettings = (path: string) => ["/settings", "/marketplace", "/pipelines"].some((p) => under(path, p));

const STICK = "faraz-settings-panel";

/** Whether the settings list stays beside this page. A panel opened from settings (SMS, club, connections) has tabs
    that live outside /settings; moving between them keeps the list until another part of the app is opened. */
export function useSettingsPanel(path: string) {
  const [first] = useState(() => { try { return sessionStorage.getItem(STICK); } catch { return null; } });
  const from = useRef<string | null>(first);
  const hub = hubOf(path)?.key ?? null;
  const shown = inSettings(path) || (!!hub && hub === from.current);
  useEffect(() => {
    from.current = shown ? hub : null;
    try { sessionStorage.setItem(STICK, from.current ?? ""); } catch { /* ignore */ }
  }, [path, hub, shown]);
  /** the main menu was used: the next page starts without the list */
  const leave = () => { from.current = null; };
  return { shown, leave };
}

/** The list entry a page belongs to; the connection tabs all sit under «پنل اتصال‌ها». */
function entryOf(path: string) {
  const own = SETTINGS_GROUPS.flatMap((g) => g.items).find((i) => under(path, i.href))?.href;
  if (own) return own;
  if (hubOf(path)?.key === "connections" || hubPaths("connections").some((p) => under(path, p))) return "/marketplace";
  if (hubOf(path)?.key === "sms") return "/settings/sms";
  if (hubOf(path)?.key === "customers") return "/settings/club";
  return under(path, "/pipelines") ? "/pipelines/edit" : "";
}

/** The settings side panel: full height next to the rail on desktop, one select on small screens. */
export default function SettingsNav() {
  const path = usePathname();
  const router = useRouter();
  const current = entryOf(path);
  const home = SETTINGS_GROUPS.find((g) => g.items.some((i) => i.href === current))?.label;
  const [open, setOpen] = useState<Record<string, boolean>>({});
  const [q, setQ] = useState("");
  const term = q.trim();
  // moving to a page of a folded group unfolds it
  useEffect(() => { if (home) setOpen((o) => ({ ...o, [home]: true })); }, [home, path]);
  const groups = SETTINGS_GROUPS.map((g) => ({ ...g, items: g.items.filter((i) => !term || i.label.includes(term) || i.desc.includes(term)) })).filter((g) => g.items.length);

  return (
    <>
      <div className="px-4 pt-4 lg:hidden">
        <label className="sr-only" htmlFor="settings-select">بخش تنظیمات</label>
        <select id="settings-select" value={current} onChange={(e) => router.push(e.target.value)} className="min-h-11 w-full text-sm">
          {SETTINGS_GROUPS.map((g) => <optgroup key={g.label} label={g.label}>{g.items.map((i) => <option key={i.href} value={i.href}>{i.label}</option>)}</optgroup>)}
        </select>
      </div>

      <aside className="sticky top-[57px] hidden h-[calc(100vh-57px)] w-60 shrink-0 flex-col self-start border-l border-line bg-card lg:flex">
        <div className="border-b border-line p-3">
          <SearchInput aria-label="جستجو در تنظیمات" placeholder="جستجو در تنظیمات" value={q} onChange={(e) => setQ(e.target.value)} onClear={() => setQ("")} />
        </div>
        <nav aria-label="بخش‌های تنظیمات" className="flex-1 space-y-1.5 overflow-y-auto p-2 [scrollbar-width:thin]">
          {groups.length === 0 && <Empty title="پیدا نشد" />}
          {groups.map((g) => {
            const shown = !!term || !!open[g.label];
            const here = g.label === home;
            return (
              <div key={g.label} className={cn("overflow-hidden rounded-xl border transition", shown ? "border-line bg-ov4" : "border-transparent")}>
                <button type="button" aria-expanded={shown} onClick={() => setOpen((o) => ({ ...o, [g.label]: !o[g.label] }))}
                  className="flex min-h-11 w-full items-center gap-2.5 px-2 text-start text-[13px] font-extrabold transition hover:bg-ov">
                  <span aria-hidden className={cn("flex h-8 w-8 shrink-0 items-center justify-center rounded-lg transition", here ? "bg-accent text-on-accent" : "bg-brand-soft text-brand")}><g.icon size={16} /></span>
                  <span className="min-w-0 flex-1 truncate">{g.label}</span>
                  <ChevronDown size={14} aria-hidden className={cn("shrink-0 text-hint transition", !shown && "rotate-90")} />
                </button>
                {shown && (
                  <ul className="mb-2 me-2 ms-6 space-y-0.5 border-s border-[var(--border-strong)] ps-2">
                    {g.items.map((i) => {
                      const on = i.href === current;
                      return (
                        <li key={i.href}>
                          <Link href={i.href} title={i.desc} aria-current={on ? "page" : undefined}
                            className={cn("flex min-h-9 items-center gap-2 rounded-lg px-2 text-[13px] transition", on ? "bg-brand-soft font-extrabold text-brand" : "text-text hover:bg-ov hover:text-brand")}>
                            <i.icon size={15} aria-hidden className={cn("shrink-0", on ? "text-brand" : "text-hint")} />
                            <span className="truncate">{i.label}</span>
                          </Link>
                        </li>
                      );
                    })}
                  </ul>
                )}
              </div>
            );
          })}
        </nav>
      </aside>
    </>
  );
}
