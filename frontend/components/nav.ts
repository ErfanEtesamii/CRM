import { Award, BarChart3, Bot, CalendarCheck, ClipboardList, Contact, Gift, Handshake, Home, KanbanSquare, LayoutDashboard, LifeBuoy, Landmark, MessageSquare, Receipt, Settings, ShieldCheck, Store, Target, type LucideIcon } from "lucide-react";

export type NavItem = { href: string; label: string; icon: LucideIcon; match?: string[] };
export type NavGroup = { key: string; label: string; items: NavItem[] };

// Every existing route is still reachable; settings pages live under the /settings hub.
export const NAV_GROUPS: NavGroup[] = [
  { key: "daily", label: "کار روزانه", items: [
    { href: "/", label: "کارهای امروز من", icon: Home },
    { href: "/activities", label: "فعالیت‌ها", icon: CalendarCheck },
  ] },
  { key: "sales", label: "فروش", items: [
    { href: "/deals", label: "معاملات", icon: Handshake },
    { href: "/cases", label: "کارت‌ها", icon: KanbanSquare },
    { href: "/people", label: "اشخاص و شرکت‌ها", icon: Contact },
    { href: "/finance", label: "صورت‌های مالی", icon: Receipt },
    { href: "/club-admin/in-person", label: "فروش حضوری", icon: Store },
  ] },
  { key: "comm", label: "ارتباط", items: [
    { href: "/sms", label: "پیامک", icon: MessageSquare },
    { href: "/tickets", label: "پشتیبانی و تیکت", icon: LifeBuoy },
    { href: "/surveys", label: "نظرسنجی‌ها", icon: Target },
    { href: "/forms", label: "فرم‌های وب", icon: ClipboardList },
    { href: "/settings/bots", label: "ربات‌ها", icon: Bot },
  ] },
  { key: "customers", label: "مشتریان", items: [
    { href: "/club-admin", label: "باشگاه مشتریان", icon: Gift, match: ["/club-admin"] },
    { href: "/warranty", label: "گارانتی", icon: ShieldCheck },
  ] },
  { key: "analytics", label: "تحلیل", items: [
    { href: "/analytics", label: "نشانگر", icon: LayoutDashboard },
    { href: "/analytics/reports/incoming", label: "گزارش‌ها", icon: BarChart3, match: ["/analytics/reports"] },
    { href: "/analytics/goals", label: "اهداف", icon: Award },
  ] },
  { key: "settings", label: "مدیریت", items: [
    { href: "/settings", label: "تنظیمات", icon: Settings, match: ["/settings"] },
  ] },
];

export const BOTTOM_TABS: NavItem[] = [
  { href: "/", label: "امروز", icon: Home },
  { href: "/deals", label: "معاملات", icon: Handshake },
  { href: "/people", label: "اشخاص", icon: Contact },
  { href: "/tickets", label: "تیکت", icon: LifeBuoy },
];

export function isActive(path: string, it: NavItem) {
  if (it.href === "/") return path === "/";
  if (it.href === "/settings" && path.startsWith("/settings/bots")) return false;
  if (it.match) return it.match.some((m) => path.startsWith(m)) && !(it.href === "/club-admin" && path.startsWith("/club-admin/in-person"));
  if (it.href === "/analytics") return path === "/analytics";
  return path.startsWith(it.href);
}

// Settings sub-navigation (the /settings hub)
export const SETTINGS_GROUPS: { label: string; items: { href: string; label: string }[] }[] = [
  { label: "کاربران و دسترسی", items: [
    { href: "/settings/users", label: "کاربران" }, { href: "/settings/roles", label: "دسترسی عملیاتی" },
    { href: "/settings/visibility", label: "مجوز مشاهده" }, { href: "/settings/teams", label: "تیم‌ها" },
  ] },
  { label: "فروش و مالی", items: [
    { href: "/settings/products", label: "محصولات" }, { href: "/settings/billing", label: "تنظیمات مالی" },
    { href: "/settings/activity-types", label: "انواع فعالیت" }, { href: "/settings/lookups", label: "برچسب و دلایل" },
    { href: "/settings/groups", label: "گروه‌بندی" }, { href: "/settings/assignment", label: "تخصیص خودکار" },
  ] },
  { label: "ارتباطات", items: [
    { href: "/settings/sms", label: "تنظیمات پیامک" }, { href: "/settings/automation", label: "اتوماسیون" },
    { href: "/settings/bots", label: "ربات‌ها" }, { href: "/settings/club", label: "تنظیمات باشگاه" },
  ] },
  { label: "یکپارچه‌سازی", items: [
    { href: "/settings/sync", label: "همگام‌سازی سفارش‌ها" }, { href: "/settings/api", label: "API و وبهوک" },
    { href: "/settings/migration", label: "مهاجرت از دیدار" },
  ] },
  { label: "داده", items: [
    { href: "/settings/import", label: "ورود اطلاعات" }, { href: "/settings/export", label: "خروجی" },
    { href: "/settings/duplicates", label: "موارد تکراری" },
  ] },
  { label: "امنیت و سوابق", items: [
    { href: "/settings/security", label: "امنیت" }, { href: "/settings/audit", label: "سوابق" },
  ] },
];
