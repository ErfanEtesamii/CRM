"use client";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import { ChevronDown, Ellipsis, Keyboard, BookOpen, LogOut, Menu as MenuIcon, Monitor, Moon, PanelRightClose, PanelRightOpen, Plus, Sun, UserRound, WifiOff } from "lucide-react";
import { api, hasToken, logout } from "@/lib/api";
import { useBillingSettings } from "@/lib/billing";
import { setDisplayCurrency } from "@/lib/fa";
import { Avatar, Drawer, Kbd, Menu, MenuItem, cn } from "@/components/ui";
import NotificationBell from "@/components/notification-bell";
import GlobalSearch from "@/components/global-search";
import Shortcuts from "@/components/shortcuts";
import { useTheme } from "@/components/providers";
import { BOTTOM_TABS, NAV_GROUPS, isActive } from "@/components/nav";

function ThemeToggle() {
  const { mode, setMode } = useTheme();
  const next = { system: "light", light: "dark", dark: "system" } as const;
  const Icon = mode === "light" ? Sun : mode === "dark" ? Moon : Monitor;
  const label = { light: "تم روشن", dark: "تم تاریک", system: "تم خودکار" }[mode];
  return (
    <button aria-label={`${label} (برای تغییر بزنید)`} title={label} onClick={() => setMode(next[mode])}
      className="flex h-9 w-9 items-center justify-center rounded-md text-hint hover:bg-ov hover:text-text"><Icon size={18} aria-hidden /></button>
  );
}

function NavList({ path, collapsed, onNavigate }: { path: string; collapsed?: boolean; onNavigate?: () => void }) {
  const [open, setOpen] = useState<Record<string, boolean>>({});
  useEffect(() => { try { setOpen(JSON.parse(localStorage.getItem("faraz-nav") ?? "{}")); } catch { /* ignore */ } }, []);
  const toggle = (k: string) => setOpen((o) => { const n = { ...o, [k]: !(o[k] ?? true) }; try { localStorage.setItem("faraz-nav", JSON.stringify(n)); } catch { /* ignore */ } return n; });
  return (
    <nav className="flex-1 space-y-3 overflow-y-auto px-3 py-2" aria-label="منوی اصلی">
      {NAV_GROUPS.map((g) => {
        const hasActive = g.items.some((i) => isActive(path, i));
        const expanded = collapsed || hasActive || (open[g.key] ?? true);
        const single = g.items.length === 1;
        return (
          <div key={g.key}>
            {!collapsed && !single && (
              <button onClick={() => toggle(g.key)} aria-expanded={expanded} className="mb-1 flex w-full items-center gap-1 px-2 text-xs font-bold text-rail-text/70 hover:text-rail-text">
                <span className="flex-1 text-start">{g.label}</span><ChevronDown size={12} aria-hidden className={cn("transition", !expanded && "-rotate-90")} />
              </button>
            )}
            {expanded && (
              <ul className="space-y-0.5">
                {g.items.map((it) => {
                  const on = isActive(path, it);
                  return (
                    <li key={it.href}>
                      <Link href={it.href} onClick={onNavigate} aria-current={on ? "page" : undefined} title={collapsed ? it.label : undefined}
                        className={cn("relative flex min-h-10 items-center gap-3 rounded-md px-3 text-sm transition", collapsed && "justify-center px-0",
                          on ? "bg-rail-on font-bold text-rail-fg" : "text-rail-text hover:bg-rail-hover")}>
                        {on && <span className="absolute inset-y-2 right-0 w-[3px] rounded-full bg-accent" aria-hidden />}
                        <it.icon size={18} aria-hidden className={on ? "text-accent" : ""} />
                        {!collapsed && <span className="truncate">{it.label}</span>}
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
  );
}

function Brand({ collapsed }: { collapsed?: boolean }) {
  return (
    <div className="flex h-16 items-center gap-3 px-5">
      <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-md bg-accent text-lg font-black text-on-accent" aria-hidden>ف</span>
      {!collapsed && <div className="leading-tight"><div className="font-extrabold text-rail-fg">فرازهنر</div><div className="text-xs text-rail-text/70">مدیریت ارتباط با مشتری</div></div>}
    </div>
  );
}

export default function AppLayout({ children }: { children: ReactNode }) {
  const router = useRouter();
  const path = usePathname();
  const [ready, setReady] = useState(false);
  const [drawer, setDrawer] = useState(false);
  const [collapsed, setCollapsed] = useState(false);
  const [online, setOnline] = useState(true);
  // deals/cases/forecast are wide work screens: the rail defaults to the icon-only rail there, remembered
  // separately per page type ("work" vs everywhere else) so a user choice on one doesn't affect the other.
  const railKey = (p: string) => (/^\/(deals|cases|forecast)(\/|$)/.test(p) ? "faraz-rail-work" : "faraz-rail");
  const railDefault = (p: string) => (railKey(p) === "faraz-rail-work" ? "1" : "0");
  useEffect(() => {
    if (!hasToken()) router.replace("/login"); else setReady(true);
  }, [router]);
  useEffect(() => { try { setCollapsed((localStorage.getItem(railKey(path)) ?? railDefault(path)) === "1"); } catch { /* ignore */ } }, [path]);
  useEffect(() => { setDrawer(false); }, [path]);
  useEffect(() => {
    setOnline(navigator.onLine);
    const on = () => setOnline(true), off = () => setOnline(false);
    window.addEventListener("online", on); window.addEventListener("offline", off);
    const k = (e: KeyboardEvent) => { const t = e.target as HTMLElement; if (e.key === "[" && !["INPUT", "TEXTAREA", "SELECT"].includes(t.tagName)) setCollapsed((c) => { try { localStorage.setItem(railKey(path), c ? "0" : "1"); } catch { /* ignore */ } return !c; }); };
    window.addEventListener("keydown", k);
    return () => { window.removeEventListener("online", on); window.removeEventListener("offline", off); window.removeEventListener("keydown", k); };
  }, [path]);
  const me = useQuery({ queryKey: ["me"], queryFn: () => api("/auth/me"), enabled: ready });
  const billing = useBillingSettings();
  useEffect(() => { if (billing.data?.display_currency) setDisplayCurrency(billing.data.display_currency); }, [billing.data?.display_currency]);
  if (!ready) return null;
  const toggleRail = () => setCollapsed((c) => { try { localStorage.setItem(railKey(path), c ? "0" : "1"); } catch { /* ignore */ } return !c; });

  return (
    <div className="flex min-h-screen">
      <aside className={cn("fixed inset-y-0 right-0 z-30 hidden flex-col bg-rail text-rail-text transition-[width] duration-300 ease-out lg:flex", collapsed ? "w-[72px]" : "w-[248px]")}>
        <Brand collapsed={collapsed} />
        <NavList path={path} collapsed={collapsed} />
        <button onClick={toggleRail} aria-label={collapsed ? "باز کردن منو" : "جمع کردن منو"} className="m-3 flex min-h-10 items-center justify-center gap-2 rounded-md text-sm text-rail-text/80 hover:bg-rail-hover">
          {collapsed ? <PanelRightOpen size={18} aria-hidden /> : <><PanelRightClose size={18} aria-hidden /> <span className="flex-1 text-start">جمع کردن</span></>}
        </button>
      </aside>

      <Drawer open={drawer} onClose={() => setDrawer(false)} title="منو">
        <Brand />
        <NavList path={path} onNavigate={() => setDrawer(false)} />
        <button onClick={logout} className="m-3 flex min-h-11 items-center gap-2 rounded-md px-3 text-sm hover:bg-rail-hover"><LogOut size={18} aria-hidden /> خروج</button>
      </Drawer>

      <div className={cn("min-w-0 flex-1 transition-[margin] duration-300 ease-out", collapsed ? "lg:mr-[72px]" : "lg:mr-[248px]")}>
        {!online && <div role="status" className="flex items-center justify-center gap-2 bg-warning-soft px-4 py-2 text-sm text-warning"><WifiOff size={16} aria-hidden /> اتصال برقرار نیست؛ تغییرات ذخیره نمی‌شوند.</div>}
        <header className="sticky top-0 z-20 flex items-center gap-2 border-b border-line bg-card/90 px-3 py-2 backdrop-blur sm:px-5" style={{ background: "color-mix(in srgb, var(--card) 88%, transparent)" }}>
          <button aria-label="باز کردن منو" onClick={() => setDrawer(true)} className="flex h-11 w-11 items-center justify-center rounded-md text-text hover:bg-ov lg:hidden"><MenuIcon size={20} aria-hidden /></button>
          <GlobalSearch />
          <Shortcuts />
          <div className="mr-auto flex items-center gap-1">
            <Menu trigger={<span className="flex h-9 items-center gap-1 rounded-md bg-accent px-3 text-sm font-bold text-on-accent hover:bg-accent-dark"><Plus size={16} aria-hidden /><span className="max-sm:hidden">افزودن</span></span>}>
              <MenuItem href="/deals?new=1">معامله</MenuItem><MenuItem href="/cases?new=1">کارت</MenuItem>
              <MenuItem href="/people?new=1">شخص یا شرکت</MenuItem><MenuItem href="/activities?new=1">فعالیت</MenuItem><MenuItem href="/sms">پیامک</MenuItem>
            </Menu>
            <NotificationBell />
            <ThemeToggle />
            <Menu trigger={<span className="flex h-11 items-center gap-2 px-1"><Avatar name={me.data?.full_name} id={me.data?.id} size={32} /><span className="max-md:hidden text-sm">{me.data?.full_name}</span></span>}>
              <MenuItem href="/settings/users"><UserRound size={16} aria-hidden /> پروفایل و رمز عبور</MenuItem>
              <MenuItem href="/help"><BookOpen size={16} aria-hidden /> آموزش</MenuItem>
              <MenuItem onClick={() => window.dispatchEvent(new CustomEvent("faraz:help"))}><Keyboard size={16} aria-hidden /> میانبرهای صفحه‌کلید <span className="mr-auto"><Kbd>?</Kbd></span></MenuItem>
              <MenuItem onClick={logout} danger><LogOut size={16} aria-hidden /> خروج</MenuItem>
            </Menu>
          </div>
        </header>
        <main id="main" tabIndex={-1} className="mx-auto w-full max-w-[1440px] p-4 outline-none md:p-6">{children}</main>
      </div>

      <nav aria-label="دسترسی سریع" className="fixed inset-x-0 bottom-0 z-30 flex border-t border-line bg-card pb-[env(safe-area-inset-bottom)] lg:hidden">
        {BOTTOM_TABS.map((it) => {
          const on = isActive(path, it);
          return (
            <Link key={it.href} href={it.href} aria-current={on ? "page" : undefined} className={cn("flex h-14 flex-1 flex-col items-center justify-center gap-0.5 text-[11px]", on ? "font-bold text-brand" : "text-hint")}>
              <it.icon size={20} aria-hidden className={on ? "text-accent" : ""} />{it.label}
            </Link>
          );
        })}
        <button onClick={() => setDrawer(true)} className="flex h-14 flex-1 flex-col items-center justify-center gap-0.5 text-[11px] text-hint"><Ellipsis size={20} aria-hidden />بیشتر</button>
      </nav>
    </div>
  );
}
