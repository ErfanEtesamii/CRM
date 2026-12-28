"use client";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import { ChevronDown, Ellipsis, Keyboard, BookOpen, LayoutList, LogOut, Menu as MenuIcon, Monitor, Moon, PanelRightClose, PanelRightOpen, Plus, Sun, UserRound, WifiOff } from "lucide-react";
import { api, hasToken, logout } from "@/lib/api";
import { useBillingSettings } from "@/lib/billing";
import { setDisplayCurrency } from "@/lib/fa";
import { Avatar, Drawer, Kbd, Menu, MenuItem, cn } from "@/components/ui";
import NotificationBell from "@/components/notification-bell";
import CompanySwitcher from "@/components/company-switcher";
import GlobalSearch from "@/components/global-search";
import Shortcuts from "@/components/shortcuts";
import { useTheme } from "@/components/providers";
import { BOTTOM_TABS, NAV_GROUPS, applyMenu, isActive, type MenuPrefs } from "@/components/nav";
import MenuCustomizer from "@/components/menu-customizer";
import HubTabs from "@/components/shell/hub-tabs";
import CallPopup from "@/components/acquisition/call-popup";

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

function NavList({ path, collapsed, onNavigate, menu }: { path: string; collapsed?: boolean; onNavigate?: () => void; menu?: MenuPrefs | null }) {
  const [open, setOpen] = useState<Record<string, boolean>>({});
  useEffect(() => { try { setOpen(JSON.parse(localStorage.getItem("faraz-nav") ?? "{}")); } catch { /* ignore */ } }, []);
  const toggle = (k: string) => setOpen((o) => { const n = { ...o, [k]: !(o[k] ?? k !== "more") }; try { localStorage.setItem("faraz-nav", JSON.stringify(n)); } catch { /* ignore */ } return n; });
  return (
    <nav className="rail-scroll flex-1 space-y-4 overflow-y-auto px-3 py-3" aria-label="منوی اصلی">
      {applyMenu(NAV_GROUPS, menu).map((g) => {
        const hasActive = g.items.some((i) => isActive(path, i));
        const more = g.key === "more";
        const expanded = more ? hasActive || (open[g.key] ?? false) : collapsed || hasActive || (open[g.key] ?? true);
        const single = g.items.length === 1;
        return (
          <div key={g.key}>
            {more && (
              <button onClick={() => toggle(g.key)} aria-expanded={expanded} title={collapsed ? g.label : undefined}
                className={cn("flex min-h-11 w-full items-center gap-3 rounded-xl px-2 text-sm text-rail-text transition hover:bg-rail-hover hover:text-rail-fg", collapsed && "justify-center")}>
                <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-rail-hover"><Ellipsis size={17} aria-hidden /></span>
                {!collapsed && <><span className="flex-1 text-start">{g.label}</span><ChevronDown size={14} aria-hidden className={cn("transition", !expanded && "rotate-90")} /></>}
              </button>
            )}
            {!more && !collapsed && !single && g.label && (
              <button onClick={() => toggle(g.key)} aria-expanded={expanded} className="mb-1.5 flex w-full items-center gap-2 px-2 text-[11px] font-extrabold tracking-wide text-rail-text opacity-60 transition hover:text-rail-text">
                <span>{g.label}</span><span className="h-px flex-1 bg-rail-on" aria-hidden /><ChevronDown size={12} aria-hidden className={cn("transition", !expanded && "-rotate-90")} />
              </button>
            )}
            {!more && collapsed && !single && g.label && <div className="mx-3 mb-2 h-px bg-rail-on" aria-hidden />}
            {expanded && (
              <ul className="space-y-1">
                {g.items.map((it) => {
                  const on = isActive(path, it);
                  return (
                    <li key={it.href}>
                      <Link href={it.href} onClick={onNavigate} aria-current={on ? "page" : undefined} title={collapsed ? it.label : undefined}
                        className={cn("group relative flex min-h-11 items-center gap-3 rounded-xl px-2 text-sm transition duration-200", collapsed && "justify-center",
                          on ? "font-bold text-rail-fg shadow-sm" : "text-rail-text hover:bg-rail-hover hover:text-rail-fg")}
                        style={on ? { background: "linear-gradient(270deg, color-mix(in srgb, var(--accent) 26%, transparent), rgba(255,255,255,.06))" } : undefined}>
                        {on && <span className="absolute inset-y-2.5 -right-3 w-1 rounded-full bg-accent" aria-hidden />}
                        <span className={cn("flex h-8 w-8 shrink-0 items-center justify-center rounded-lg transition duration-200 group-hover:scale-105", on ? "bg-accent text-on-accent shadow-md" : "bg-rail-hover")}><it.icon size={17} aria-hidden /></span>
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



function UserCard({ me, collapsed }: { me: any; collapsed?: boolean }) {
  if (!me) return null;
  return (
    <div className={cn("mx-3 mb-2 flex items-center gap-3 rounded-xl bg-rail-hover p-2.5", collapsed && "justify-center bg-transparent p-0")} title={collapsed ? me.full_name : undefined}>
      <Avatar name={me.full_name} id={me.id} size={34} />
      {!collapsed && <div className="min-w-0 leading-tight"><div className="truncate text-sm font-bold text-rail-fg">{me.full_name}</div><div className="truncate text-[11px] text-rail-text opacity-70">{me.email ?? "کاربر سیستم"}</div></div>}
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
  const [customize, setCustomize] = useState(false);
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
    // navigator.onLine alone is unreliable (Windows reports "no internet" on restricted networks while the CRM on
    // localhost or the office server works), so the banner only shows when the CRM server itself does not answer.
    const reachable = () => fetch("/api/health", { cache: "no-store" }).then((r) => r.ok, () => false);
    const check = () => { if (navigator.onLine) setOnline(true); else reachable().then(setOnline); };
    check();
    const on = () => setOnline(true), off = () => { reachable().then(setOnline); };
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
      <aside className={cn("fixed inset-y-0 right-0 z-30 hidden flex-col border-l border-rail-hover bg-rail text-rail-text shadow-lg transition-[width] duration-300 ease-out lg:flex", collapsed ? "w-[76px]" : "w-[264px]")}
        style={{ background: "linear-gradient(180deg, var(--rail) 0%, color-mix(in srgb, var(--rail) 82%, black) 100%)" }}>
        <CompanySwitcher collapsed={collapsed} />
        <NavList path={path} collapsed={collapsed} menu={me.data?.settings?.menu} />
        <UserCard me={me.data} collapsed={collapsed} />
        <button onClick={toggleRail} aria-label={collapsed ? "باز کردن منو" : "جمع کردن منو"} className="mx-3 mb-3 flex min-h-10 items-center justify-center gap-2 rounded-xl text-sm text-rail-text opacity-80 transition hover:bg-rail-hover hover:text-rail-fg">
          {collapsed ? <PanelRightOpen size={18} aria-hidden /> : <><PanelRightClose size={18} aria-hidden /> <span className="flex-1 text-start">جمع کردن</span></>}
        </button>
      </aside>

      <Drawer open={drawer} onClose={() => setDrawer(false)} title="منو">
        <CompanySwitcher />
        <NavList path={path} onNavigate={() => setDrawer(false)} menu={me.data?.settings?.menu} />
        <button onClick={logout} className="m-3 flex min-h-11 items-center gap-2 rounded-md px-3 text-sm hover:bg-rail-hover"><LogOut size={18} aria-hidden /> خروج</button>
      </Drawer>

      <div className={cn("min-w-0 flex-1 transition-[margin] duration-300 ease-out", collapsed ? "lg:mr-[76px]" : "lg:mr-[264px]")}>
        {!online && <div role="status" className="flex items-center justify-center gap-2 bg-warning-soft px-4 py-2 text-sm text-warning"><WifiOff size={16} aria-hidden /> اتصال برقرار نیست؛ تغییرات ذخیره نمی‌شوند.</div>}
        <header className="sticky top-0 z-20 flex items-center gap-2 border-b border-line bg-card/90 px-3 py-2 backdrop-blur sm:px-5" style={{ background: "color-mix(in srgb, var(--card) 88%, transparent)" }}>
          <button aria-label="باز کردن منو" onClick={() => setDrawer(true)} className="flex h-11 w-11 items-center justify-center rounded-md text-text hover:bg-ov lg:hidden"><MenuIcon size={20} aria-hidden /></button>
          <GlobalSearch />
          <Shortcuts />
          <div className="mr-auto flex items-center gap-1">
            <Menu trigger={<span className="flex h-9 items-center gap-1 rounded-md bg-accent px-3 text-sm font-bold text-on-accent hover:bg-accent-dark"><Plus size={16} aria-hidden /><span className="max-sm:hidden">افزودن</span></span>}>
              <MenuItem href="/deals?new=1">معامله</MenuItem><MenuItem href="/cases?new=1">کارت</MenuItem>
              <MenuItem href="/people?new=1">شخص یا شرکت</MenuItem><MenuItem href="/activities?new=1">فعالیت</MenuItem><MenuItem href="/sms">پیامک</MenuItem>
              <MenuItem href="/club-admin/in-person">فروش حضوری</MenuItem>
              <MenuItem href="/acquisition?tab=events">سرنخ نمایشگاه</MenuItem>
            </Menu>
            <NotificationBell />
            <ThemeToggle />
            <Menu trigger={<span className="flex h-11 items-center gap-2 px-1"><Avatar name={me.data?.full_name} id={me.data?.id} size={32} /><span className="max-md:hidden text-sm">{me.data?.full_name}</span></span>}>
              <MenuItem href="/settings/users"><UserRound size={16} aria-hidden /> پروفایل و رمز عبور</MenuItem>
              <MenuItem onClick={() => setCustomize(true)}><LayoutList size={16} aria-hidden /> شخصی‌سازی منو</MenuItem>
              <MenuItem href="/help"><BookOpen size={16} aria-hidden /> آموزش</MenuItem>
              <MenuItem onClick={() => window.dispatchEvent(new CustomEvent("faraz:help"))}><Keyboard size={16} aria-hidden /> میانبرهای صفحه‌کلید <span className="mr-auto"><Kbd>?</Kbd></span></MenuItem>
              <MenuItem onClick={logout} danger><LogOut size={16} aria-hidden /> خروج</MenuItem>
            </Menu>
          </div>
        </header>
        <main id="main" tabIndex={-1} className="mx-auto w-full max-w-[1440px] p-4 outline-none md:p-6"><HubTabs permissions={me.data?.permissions} />{children}</main>
      </div>
      <CallPopup />
      <MenuCustomizer open={customize} onClose={() => setCustomize(false)} prefs={me.data?.settings?.menu} />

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
