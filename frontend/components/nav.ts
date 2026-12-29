import { BookOpen, ClipboardList, KanbanSquare, Magnet, Receipt, StickyNote, Store, Target, Hash, BarChart3, CalendarCheck, CalendarDays, Contact, Copy, FileCog, FileSpreadsheet, FileUp, Gift, Handshake, History, Home, KeySquare, Landmark, LifeBuoy, MessageSquare, Package, PackageCheck, PlugZap, Settings, ShieldCheck, Sparkles, Tags, Users, Users2, Workflow, type LucideIcon } from "lucide-react";

import { hubPaths } from "@/components/shell/hubs";

export type NavItem = { href: string; label: string; icon: LucideIcon; match?: string[] };
export type NavGroup = { key: string; label: string; items: NavItem[] };

// Every existing route is still reachable; settings pages live under the /settings hub.
export const NAV_GROUPS: NavGroup[] = [
  { key: "main", label: "نمای کلی", items: [
    { href: "/", label: "خانه", icon: Home },
    { href: "/today", label: "امروز", icon: CalendarDays, match: hubPaths("today") },
    { href: "/deals", label: "فروش", icon: Handshake, match: ["/forecast", ...hubPaths("sales")] },
    { href: "/people", label: "مشتریان", icon: Contact, match: ["/companies", ...hubPaths("customers")] },
    { href: "/order-automation", label: "سفارش‌ها", icon: PackageCheck },
    { href: "/sms", label: "پیامک", icon: MessageSquare, match: ["/sms", "/settings/sms"] },
    { href: "/tickets", label: "پشتیبانی", icon: LifeBuoy, match: hubPaths("support") },
    { href: "/analytics", label: "گزارش‌ها", icon: BarChart3, match: ["/analytics"] },
    { href: "/settings", label: "تنظیمات", icon: Settings, match: ["/settings", "/pipelines"] },
  ] },
  // everything else is one tap away, folded under «بیشتر»
  { key: "more", label: "بیشتر", items: [
    { href: "/activities", label: "فعالیت‌ها", icon: CalendarCheck },
    { href: "/notes", label: "یادداشت‌ها", icon: StickyNote },
    { href: "/cases", label: "کارت‌ها", icon: KanbanSquare },
    { href: "/finance", label: "صورت‌های مالی", icon: Receipt },
    { href: "/club-admin", label: "باشگاه", icon: Gift },
    { href: "/club-admin/in-person", label: "فروش حضوری", icon: Store },
    { href: "/acquisition", label: "جذب مشتری", icon: Magnet },
    { href: "/forms", label: "فرم‌های وب", icon: ClipboardList },
    { href: "/warranty", label: "گارانتی", icon: ShieldCheck },
    { href: "/surveys", label: "نظرسنجی‌ها", icon: Target },
    { href: "/api-panel", label: "اتصال‌ها", icon: PlugZap, match: hubPaths("connections") },
    { href: "/help", label: "آموزش", icon: BookOpen },
  ] },
];

export const BOTTOM_TABS: NavItem[] = [
  { href: "/", label: "خانه", icon: Home },
  { href: "/today", label: "امروز", icon: CalendarDays },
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

const under = (path: string, base: string) => path === base || (base !== "/" && path.startsWith(`${base}/`));
export function isActive(path: string, it: NavItem) {
  // some /settings pages belong to the SMS, customer and connection entries, not to «تنظیمات»
  if (it.href === "/settings" && ["/settings/sms", "/settings/club", ...hubPaths("connections")].some((p) => under(path, p))) return false;
  if (it.href === "/club-admin" && under(path, "/club-admin/in-person")) return false;
  return (it.match ?? [it.href]).some((m) => under(path, m));
}

// Settings sub-navigation (the /settings hub)
export const SETTINGS_GROUPS: { label: string; icon: LucideIcon; items: { href: string; label: string; icon: LucideIcon; desc: string }[] }[] = [
  { label: "کاربران و دسترسی", icon: Users, items: [
    { href: "/settings/users", label: "کاربران", icon: Users, desc: "دعوت، نقش و غیرفعال‌سازی کاربران" },
    { href: "/settings/roles", label: "دسترسی عملیاتی", icon: KeySquare, desc: "نقش‌ها و مجوزهای هر عملیات" },
    { href: "/settings/visibility", label: "مجوز مشاهده", icon: ShieldCheck, desc: "چه کسی چه مواردی را می‌بیند" },
    { href: "/settings/teams", label: "تیم‌ها", icon: Users2, desc: "گروه‌بندی کاربران زیر یک مدیر" },
  ] },
  { label: "فروش و مالی", icon: Landmark, items: [
    { href: "/settings/products", label: "محصولات", icon: Package, desc: "کاتالوگ محصولات و موجودی" },
    { href: "/settings/billing", label: "تنظیمات مالی", icon: Landmark, desc: "فاکتور، پیش‌فاکتور و واحد نمایش مبالغ" },
    { href: "/pipelines/edit", label: "کاریزها", icon: Workflow, desc: "ویرایش مراحل کاریز معاملات و کارت‌ها" },
    { href: "/settings/activity-types", label: "انواع فعالیت", icon: CalendarCheck, desc: "انواع فعالیت و آیکون‌های آن‌ها" },
    { href: "/settings/hashtags", label: "هشتگ یادداشت‌ها", icon: Hash, desc: "هشتگ‌های پیشنهادی هنگام نوشتن یادداشت" },
    { href: "/settings/lookups", label: "برچسب و دلایل", icon: Tags, desc: "برچسب‌ها، شیوه آشنایی و دلایل شکست" },
    { href: "/settings/groups", label: "گروه‌بندی", icon: FileCog, desc: "دسته‌بندی محصولات و موارد" },
    { href: "/settings/assignment", label: "تخصیص خودکار", icon: Sparkles, desc: "قواعد تخصیص خودکار معاملات به کاربران" },
  ] },
  { label: "خودکارسازی و پنل‌ها", icon: Workflow, items: [
    { href: "/settings/automation", label: "اتوماسیون", icon: Workflow, desc: "برنامه‌های پیگیری و اتوماسیون" },
    { href: "/settings/sms", label: "پنل پیامک", icon: MessageSquare, desc: "خط‌ها، قالب‌ها و پیامک سفارش‌ها" },
    { href: "/marketplace", label: "پنل اتصال‌ها", icon: PlugZap, desc: "فروشگاه‌ها، ربات‌ها، API و حسابداری" },
    { href: "/settings/club", label: "پنل باشگاه", icon: Gift, desc: "سطح‌ها، امتیاز و قواعد باشگاه مشتریان" },
  ] },
  { label: "داده", icon: FileSpreadsheet, items: [
    { href: "/settings/import", label: "ورود اطلاعات", icon: FileUp, desc: "ورود گروهی اشخاص، شرکت‌ها و معاملات" },
    { href: "/settings/export", label: "خروجی", icon: FileSpreadsheet, desc: "دانلود خروجی‌های آماده‌شده" },
    { href: "/settings/migration", label: "مهاجرت از دیدار", icon: FileUp, desc: "ورود داده از دیدار" },
    { href: "/settings/duplicates", label: "موارد تکراری", icon: Copy, desc: "یافتن و ادغام موارد تکراری" },
  ] },
  { label: "امنیت و سوابق", icon: ShieldCheck, items: [
    { href: "/settings/security", label: "امنیت", icon: ShieldCheck, desc: "رمز عبور، ورود ناموفق و قفل حساب" },
    { href: "/settings/audit", label: "سوابق", icon: History, desc: "تاریخچه تغییرات و ورودها" },
  ] },
];
