"use client";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useState, type CSSProperties, type ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import { ChevronDown, Ellipsis, Keyboard, BookOpen, LayoutList, LogOut, Menu as MenuIcon, Monitor, Moon, PanelRightClose, PanelRightOpen, Plus, RotateCw, Sun, UserRound, WifiOff } from "lucide-react";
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
import SettingsNav, { useSettingsPanel } from "@/components/shell/settings-nav";
import HubTabs from "@/components/shell/hub-tabs";
import CallPopup from "@/components/acquisition/call-popup";
import PageLoader from "@/components/shell/page-loader";
import { MoreFlyout, useRailTip } from "@/components/shell/rail-flyout";
import dayjs from "dayjs";
import { TZ, todayText } from "@/lib/jalali";

const greetingFor = (hour: number) => (hour >= 5 && hour < 12 ? "صبح بخیر" : hour >= 12 && hour < 19 ? "عصر بخیر" : "شب بخیر");

function ThemeToggle() {
  const { mode, setMode } = useTheme();
  const next = { system: "light", light: "dark", dark: "system" } as const;
  const Icon = mode === "light" ? Sun : mode === "dark" ? Moon : Monitor;
  const label = { light: "تم روشن", dark: "تم تاریک", system: "تم خودکار" }[mode];
  return (
    <button aria-label={`${label} (برای تغییر بزنید)`} title={label} onClick={() => setMode(next[mode])}
      className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl text-hint hover:bg-ov hover:text-text"><Icon size={18} aria-hidden /></button>
  );
}

function NavList({ path, collapsed, onNavigate, menu, flyout, onCustomize }: { path: string; collapsed?: boolean; onNavigate?: () => void; menu?: MenuPrefs | null; flyout?: boolean; onCustomize?: () => void }) {
  const [open, setOpen] = useState<Record<string, boolean>>({});
  useEffect(() => { try { setOpen(JSON.parse(localStorage.getItem("faraz-nav") ?? "{}")); } catch { /* ignore */ } }, []);
  // a page that already shows as a tab under a main entry lights that entry up; «بیشتر» then stays folded
  const mainActive = NAV_GROUPS[0].items.some((it) => isActive(path, it));
  // on the desktop rail «بیشتر» opens a panel beside the rail; in the phone drawer it unfolds in place
  const [moreOpen, setMoreOpen] = useState(false);
  const moreRef = useRef<HTMLButtonElement>(null);
  const { tip, bubble, hide } = useRailTip(!!collapsed);
  useEffect(() => { setMoreOpen(false); hide(); }, [path]);
  const toggle = (k: string) => setOpen((o) => { const n = { ...o, [k]: !(o[k] ?? k !== "more") }; try { localStorage.setItem("faraz-nav", JSON.stringify(n)); } catch { /* ignore */ } return n; });
  return (
    <nav className="rail-scroll flex-1 space-y-4 overflow-y-auto px-3 py-3" aria-label="منوی اصلی" onScroll={hide}>
      {applyMenu(NAV_GROUPS, menu).map((g) => {
        const hasActive = g.items.some((i) => isActive(path, i));
        const more = g.key === "more";
        const panelMore = more && flyout;
        const expanded = panelMore ? false : more ? (hasActive && !mainActive) || (open[g.key] ?? false) : collapsed || hasActive || (open[g.key] ?? true);
        const single = g.items.length === 1;
        return (
          <div key={g.key}>
            {more && (
              <button ref={moreRef} onClick={() => { hide(); if (panelMore) setMoreOpen((o) => !o); else toggle(g.key); }} aria-expanded={panelMore ? moreOpen : expanded} aria-label={collapsed ? g.label : undefined} {...(moreOpen ? {} : tip("موارد بیشتر"))}
                className={cn("flex min-h-11 w-full items-center gap-3 rounded-xl px-2 text-sm text-rail-text transition hover:bg-rail-hover hover:text-rail-fg", collapsed && "justify-center", panelMore && (moreOpen || (hasActive && !mainActive)) && "bg-rail-on font-bold text-rail-fg")}>
                <span className="flex h-8 w-8 shrink-0 items-center justify-center"><Ellipsis size={18} aria-hidden /></span>
                {!collapsed && <><span className="flex-1 text-start">{g.label}</span><ChevronDown size={14} aria-hidden className={cn("transition", !(panelMore ? moreOpen : expanded) && "rotate-90")} /></>}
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
                      <Link href={it.href} onClick={onNavigate} aria-current={on ? "page" : undefined} aria-label={collapsed ? it.label : undefined} {...tip(it.label)}
                        className={cn("group relative flex min-h-11 items-center gap-3 rounded-xl px-2 text-sm transition duration-200", collapsed && "justify-center",
                          on ? "bg-rail-on font-bold text-rail-fg" : "text-rail-text hover:bg-rail-hover hover:text-rail-fg")}>
                        
                        <span className="flex h-8 w-8 shrink-0 items-center justify-center"><it.icon size={18} aria-hidden /></span>
                        {!collapsed && <span className="truncate">{it.label}</span>}
                      </Link>
                    </li>
                  );
                })}
              </ul>
            )}
            {panelMore && moreOpen && <MoreFlyout title={g.label} items={g.items} path={path} anchor={moreRef} onClose={() => setMoreOpen(false)} onNavigate={onNavigate} onCustomize={onCustomize} />}
          </div>
        );
      })}
      {bubble}
    </nav>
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
  const railTip = useRailTip(collapsed);
  // the home page greets the user by name; the clock keeps it current while the page stays open
  const [now, setNow] = useState(() => dayjs().tz(TZ));
  useEffect(() => {
    const timer = setInterval(() => setNow(dayjs().tz(TZ)), 60_000);
    return () => clearInterval(timer);
  }, []);
  // settings pages bring their own side list, so the rail folds there too (two full menus took a third of the screen).
  // deals/cases/forecast are wide work screens: the rail defaults to the icon-only rail there, remembered
  // separately per page type ("work" vs everywhere else) so a user choice on one doesn't affect the other.
  const panel = useSettingsPanel(path);
  const railKey = (p: string) => (/^\/(deals|cases|forecast)(\/|$)/.test(p) ? "faraz-rail-work" : panel.shown ? "faraz-rail-settings" : "faraz-rail");
  const railDefault = (p: string) => (railKey(p) === "faraz-rail" ? "0" : "1");
  useEffect(() => {
    if (!hasToken()) router.replace("/login"); else setReady(true);
  }, [router]);
  useEffect(() => { try { setCollapsed((localStorage.getItem(railKey(path)) ?? railDefault(path)) === "1"); } catch { /* ignore */ } }, [path, panel.shown]);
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
  // the home page shows the artwork behind a see-through top bar
  const home = path === "/";
  const subtitle = me.data?.role?.name ? `پنل ${me.data.role.name}` : undefined;
  const pill = "flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-card text-text shadow-md hover:bg-card2";
  const toggleRail = () => setCollapsed((c) => { try { localStorage.setItem(railKey(path), c ? "0" : "1"); } catch { /* ignore */ } return !c; });

  return (
    <div className="isolate flex min-h-screen" style={{ "--rail-w": collapsed ? "100px" : "264px" } as CSSProperties}>
      <aside className={cn("fixed bottom-3 right-3 top-3 z-30 hidden flex-col rounded-3xl border border-rail-on text-rail-text shadow-lg backdrop-blur-md transition-[width] duration-300 ease-out lg:flex", collapsed ? "w-[76px]" : "w-[240px]")} style={{ background: "color-mix(in srgb, var(--rail) 90%, transparent)" }}>
        <CompanySwitcher collapsed={collapsed} subtitle={subtitle} />
        <NavList path={path} collapsed={collapsed} menu={me.data?.settings?.menu} onNavigate={panel.leave} flyout onCustomize={() => setCustomize(true)} />
        <button onClick={toggleRail} aria-label={collapsed ? "باز کردن منو" : "جمع کردن منو"} {...railTip.tip(collapsed ? "باز کردن منو" : "جمع کردن منو")} className={cn("mx-3 flex min-h-11 items-center gap-3 border-t border-rail-on px-2 text-sm transition hover:text-rail-fg", collapsed && "justify-center")}>
          <span className="flex h-8 w-8 shrink-0 items-center justify-center">{collapsed ? <PanelRightOpen size={18} aria-hidden /> : <PanelRightClose size={18} aria-hidden />}</span>
          {!collapsed && <span>جمع کردن منو</span>}
        </button>
        <div className={cn("flex items-center gap-3 border-t border-rail-on p-3", collapsed && "flex-col")}>
          <Avatar name={me.data?.full_name} id={me.data?.id} size={36} />
          {!collapsed && (
            <div className="min-w-0 flex-1 leading-tight">
              <div className="truncate text-sm font-bold text-rail-fg">{me.data?.full_name}</div>
              <div className="truncate text-xs">{me.data?.role?.name}</div>
            </div>
          )}
          <button onClick={logout} aria-label="خروج" {...railTip.tip("خروج")} className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl hover:bg-rail-hover hover:text-rail-fg"><LogOut size={18} aria-hidden /></button>
        </div>
      </aside>
      {railTip.bubble}

      <Drawer open={drawer} onClose={() => setDrawer(false)} title="منو">
        <CompanySwitcher subtitle={subtitle} />
        <NavList path={path} onNavigate={() => { panel.leave(); setDrawer(false); }} menu={me.data?.settings?.menu} />
        <button onClick={logout} className="m-3 flex min-h-11 items-center gap-2 rounded-md px-3 text-sm hover:bg-rail-hover"><LogOut size={18} aria-hidden /> خروج</button>
      </Drawer>

      <div className={cn("min-w-0 flex-1 transition-[margin] duration-300 ease-out", collapsed ? "lg:mr-[100px]" : "lg:mr-[264px]")}>
        {!online && <div role="status" className="flex items-center justify-center gap-2 bg-warning-soft px-4 py-2 text-sm text-warning"><WifiOff size={16} aria-hidden /> اتصال برقرار نیست؛ تغییرات ذخیره نمی‌شوند.</div>}
        <header className={cn("sticky top-0 z-20 flex items-center gap-2 px-3 py-2 sm:px-5", home ? "justify-end pt-4" : "border-b border-line backdrop-blur")}
          style={home ? undefined : { background: "color-mix(in srgb, var(--card) 88%, transparent)" }}>
          <button aria-label="باز کردن منو" onClick={() => setDrawer(true)} className={cn(pill, "lg:hidden", !home && "bg-transparent text-text shadow-none hover:bg-ov")}><MenuIcon size={20} aria-hidden /></button>
          <GlobalSearch />
          <Shortcuts />
          {home && (
            <span className="flex h-10 shrink-0 items-center gap-2 rounded-xl bg-card px-4 text-sm font-bold shadow-md max-md:hidden">
              {greetingFor(now.hour())}{me.data?.full_name && `، ${me.data.full_name}`}
              <span className="opacity-50">·</span>
              {todayText(now)}
            </span>
          )}
          <div className={cn("flex h-10 items-center gap-1", home ? "rounded-xl bg-card px-1 shadow-md" : "mr-auto")}>
            <Menu trigger={<span className="flex h-10 items-center gap-1 rounded-xl px-3 text-sm font-bold text-text hover:bg-ov"><Plus size={16} aria-hidden /><span className="max-sm:hidden">افزودن</span></span>}>
              <MenuItem href="/deals?new=1">معامله</MenuItem><MenuItem href="/cases?new=1">کارت</MenuItem>
              <MenuItem href="/people?new=1">شخص یا شرکت</MenuItem><MenuItem href="/activities?new=1">فعالیت</MenuItem><MenuItem href="/sms">پیامک</MenuItem>
              <MenuItem href="/club-admin/in-person">فروش حضوری</MenuItem>
              <MenuItem href="/acquisition?tab=events">سرنخ نمایشگاه</MenuItem>
            </Menu>
            <NotificationBell />
            <ThemeToggle />
            <Menu trigger={<span className="flex h-10 w-10 shrink-0 items-center justify-center"><Avatar name={me.data?.full_name} id={me.data?.id} size={32} /></span>}>
              <MenuItem href="/settings/users"><UserRound size={16} aria-hidden /> پروفایل و رمز عبور</MenuItem>
              <MenuItem onClick={() => setCustomize(true)}><LayoutList size={16} aria-hidden /> شخصی‌سازی منو</MenuItem>
              <MenuItem href="/help"><BookOpen size={16} aria-hidden /> آموزش</MenuItem>
              <MenuItem onClick={() => window.dispatchEvent(new CustomEvent("faraz:help"))}><Keyboard size={16} aria-hidden /> میانبرهای صفحه‌کلید <span className="mr-auto"><Kbd>?</Kbd></span></MenuItem>
              <MenuItem onClick={logout} danger><LogOut size={16} aria-hidden /> خروج</MenuItem>
            </Menu>
          </div>
          {home && <>
            <button type="button" onClick={toggleRail} aria-label="نمایش یا جمع کردن پنل کناری" title="منوی کناری" className={cn(pill, "max-lg:hidden")}><MenuIcon size={18} aria-hidden /></button>
            <button type="button" onClick={() => location.reload()} aria-label="تازه‌سازی" title="تازه‌سازی" className={pill}><RotateCw size={18} aria-hidden /></button>
          </>}
        </header>
        <div className="flex flex-col lg:flex-row">
        {panel.shown && <SettingsNav />}
        <main id="main" tabIndex={-1} className={cn("mx-auto w-full min-w-0 flex-1 p-4 outline-none md:px-6 md:py-5", railKey(path) !== "faraz-rail-work" && "max-w-[1760px]")}><HubTabs permissions={me.data?.permissions} />{children}</main>
        </div>
      </div>
      <CallPopup />
      <PageLoader path={path} />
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
