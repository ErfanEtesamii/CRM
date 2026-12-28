import { Award, BookOpen, Hash, Magnet, StickyNote, BarChart3, CalendarCheck, Contact, Copy, FileCog, FileSpreadsheet, FileUp, Gift, Handshake, History, Home, KanbanSquare, KeySquare, Landmark, LayoutDashboard, LifeBuoy, MessageSquare, Package, PackageCheck, PlugZap, Receipt, Settings, ShieldCheck, Sparkles, Tags, Target, Users, Users2, Workflow, type LucideIcon } from "lucide-react";

import { HUBS, hubPaths } from "@/components/shell/hubs";

export type NavItem = { href: string; label: string; icon: LucideIcon; match?: string[] };
export type NavGroup = { key: string; label: string; items: NavItem[] };

// Every existing route is still reachable; settings pages live under the /settings hub.
export const NAV_GROUPS: NavGroup[] = [
  { key: "daily", label: "کار روزانه", items: [
    { href: "/", label: "کارهای امروز من", icon: Home },
    { href: "/activities", label: "فعالیت‌ها", icon: CalendarCheck },
    { href: "/notes", label: "یادداشت‌ها", icon: StickyNote },
  ] },
  { key: "sales", label: "فروش", items: [
    { href: "/deals", label: "معاملات", icon: Handshake },
    { href: "/cases", label: "کارت‌ها", icon: KanbanSquare },
    { href: "/people", label: "اشخاص و شرکت‌ها", icon: Contact },
    { href: "/finance", label: "صورت‌های مالی", icon: Receipt },
  ] },
  { key: "shop", label: "فروشگاه", items: [
    { href: "/order-automation", label: "اتوماسیون سفارشات", icon: PackageCheck },
    { href: "/warranty", label: "گارانتی", icon: ShieldCheck },
  ] },
  { key: "comm", label: "ارتباط", items: [
    { href: "/sms", label: "پیامک", icon: MessageSquare, match: ["/sms", "/settings/sms"] },
    { href: "/tickets", label: "پشتیبانی و تیکت", icon: LifeBuoy },
    { href: "/surveys", label: "نظرسنجی‌ها", icon: Target },
  ] },
  { key: "customers", label: "مشتریان", items: [
    { href: "/acquisition", label: "جذب مشتری", icon: Magnet, match: hubPaths("acquisition") },
    { href: "/club-admin", label: "باشگاه مشتریان", icon: Gift, match: ["/club-admin", "/settings/club"] },
  ] },
  { key: "analytics", label: "تحلیل", items: [
    { href: "/analytics", label: "نشانگر", icon: LayoutDashboard },
    { href: "/analytics/reports/incoming", label: "گزارش‌ها", icon: BarChart3, match: ["/analytics/reports"] },
    { href: "/analytics/goals", label: "اهداف", icon: Award },
  ] },
  { key: "settings", label: "مدیریت", items: [
    { href: "/marketplace", label: "اتصال‌ها", icon: PlugZap, match: hubPaths("connections") },
    { href: "/settings", label: "تنظیمات", icon: Settings, match: ["/settings"] },
  ] },
  { key: "help", label: "راهنما", items: [
    { href: "/help", label: "آموزش", icon: BookOpen },
  ] },
];

export const BOTTOM_TABS: NavItem[] = [
  { href: "/", label: "امروز", icon: Home },
  { href: "/deals", label: "معاملات", icon: Handshake },
  { href: "/people", label: "اشخاص", icon: Contact },
  { href: "/tickets", label: "تیکت", icon: LifeBuoy },
];

/** Sidebar personalisation (Didar: «منوی کناری قابل شخصی‌سازی»): hidden items and per-group order, kept in user settings. */
export type MenuPrefs = { hidden?: string[]; order?: Record<string, string[]> };
export const LOCKED = new Set(["/", "/settings"]);
export function applyMenu(groups: NavGroup[], prefs?: MenuPrefs | null): NavGroup[] {
  const hidden = new Set((prefs?.hidden ?? []).filter((h) => !LOCKED.has(h)));
  return groups.map((g) => {
    const ord = prefs?.order?.[g.key] ?? [];
    const rank = (h: string) => { const i = ord.indexOf(h); return i < 0 ? 1000 : i; };
    const items = g.items.map((it, i) => ({ it, i })).sort((a, b) => rank(a.it.href) - rank(b.it.href) || a.i - b.i).map((x) => x.it).filter((it) => !hidden.has(it.href));
    return { ...g, items };
  }).filter((g) => g.items.length);
}

export function isActive(path: string, it: NavItem) {
  if (it.href === "/") return path === "/";
  // pages that moved into their own panel no longer light up «تنظیمات»
  if (it.href === "/settings" && HUBS.some((h) => h.tabs.some((t) => path.startsWith(t.href) && t.href.startsWith("/settings/")))) return false;
  if (it.match) return it.match.some((m) => path === m || path.startsWith(`${m}/`));
  if (it.href === "/analytics") return path === "/analytics";
  return path.startsWith(it.href);
}

// Settings sub-navigation (the /settings hub)
export const SETTINGS_GROUPS: { label: string; items: { href: string; label: string; icon: LucideIcon; desc: string }[] }[] = [
  { label: "کاربران و دسترسی", items: [
    { href: "/settings/users", label: "کاربران", icon: Users, desc: "دعوت، نقش و غیرفعال‌سازی کاربران" },
    { href: "/settings/roles", label: "دسترسی عملیاتی", icon: KeySquare, desc: "نقش‌ها و مجوزهای هر عملیات" },
    { href: "/settings/visibility", label: "مجوز مشاهده", icon: ShieldCheck, desc: "چه کسی چه مواردی را می‌بیند" },
    { href: "/settings/teams", label: "تیم‌ها", icon: Users2, desc: "گروه‌بندی کاربران زیر یک مدیر" },
  ] },
  { label: "فروش و مالی", items: [
    { href: "/settings/products", label: "محصولات", icon: Package, desc: "کاتالوگ محصولات و موجودی" },
    { href: "/settings/billing", label: "تنظیمات مالی", icon: Landmark, desc: "فاکتور، پیش‌فاکتور و واحد نمایش مبالغ" },
    { href: "/pipelines/edit", label: "کاریزها", icon: Workflow, desc: "ویرایش مراحل کاریز معاملات و کارت‌ها" },
    { href: "/settings/activity-types", label: "انواع فعالیت", icon: CalendarCheck, desc: "انواع فعالیت و آیکون‌های آن‌ها" },
    { href: "/settings/hashtags", label: "هشتگ یادداشت‌ها", icon: Hash, desc: "هشتگ‌های پیشنهادی هنگام نوشتن یادداشت" },
    { href: "/settings/lookups", label: "برچسب و دلایل", icon: Tags, desc: "برچسب‌ها، شیوه آشنایی و دلایل شکست" },
    { href: "/settings/groups", label: "گروه‌بندی", icon: FileCog, desc: "دسته‌بندی محصولات و موارد" },
    { href: "/settings/assignment", label: "تخصیص خودکار", icon: Sparkles, desc: "قواعد تخصیص خودکار معاملات به کاربران" },
  ] },
  { label: "خودکارسازی و پنل‌ها", items: [
    { href: "/settings/automation", label: "اتوماسیون", icon: Workflow, desc: "برنامه‌های پیگیری و اتوماسیون" },
    { href: "/settings/sms", label: "پنل پیامک", icon: MessageSquare, desc: "خط‌ها، قالب‌ها و پیامک سفارش‌ها" },
    { href: "/marketplace", label: "پنل اتصال‌ها", icon: PlugZap, desc: "فروشگاه‌ها، ربات‌ها، API و حسابداری" },
    { href: "/settings/club", label: "پنل باشگاه", icon: Gift, desc: "سطح‌ها، امتیاز و قواعد باشگاه مشتریان" },
  ] },
  { label: "داده", items: [
    { href: "/settings/import", label: "ورود اطلاعات", icon: FileUp, desc: "ورود گروهی اشخاص، شرکت‌ها و معاملات" },
    { href: "/settings/export", label: "خروجی", icon: FileSpreadsheet, desc: "دانلود خروجی‌های آماده‌شده" },
    { href: "/settings/migration", label: "مهاجرت از دیدار", icon: FileUp, desc: "ورود داده از دیدار" },
    { href: "/settings/duplicates", label: "موارد تکراری", icon: Copy, desc: "یافتن و ادغام موارد تکراری" },
  ] },
  { label: "امنیت و سوابق", items: [
    { href: "/settings/security", label: "امنیت", icon: ShieldCheck, desc: "رمز عبور، ورود ناموفق و قفل حساب" },
    { href: "/settings/audit", label: "سوابق", icon: History, desc: "تاریخچه تغییرات و ورودها" },
  ] },
];
