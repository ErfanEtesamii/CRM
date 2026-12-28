import { Award, Blocks, BookOpen, Calculator, CalendarHeart, Hash, Magnet, PhoneIncoming, StickyNote, BarChart3, Bot, CalendarCheck, ClipboardList, Contact, Copy, FileCog, FileSpreadsheet, FileUp, Gift, Handshake, History, Home, KanbanSquare, KeySquare, Landmark, LayoutDashboard, LifeBuoy, Link2, MessageSquare, Package, PackageCheck, PlugZap, Receipt, Settings, ShieldCheck, Sparkles, Store, Tags, Target, Users, Users2, Workflow, type LucideIcon } from "lucide-react";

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
    { href: "/club-admin/in-person", label: "فروش حضوری", icon: Store },
    { href: "/order-automation", label: "اتوماسیون سفارشات", icon: PackageCheck },
    { href: "/api-panel", label: "پنل API", icon: PlugZap },
  ] },
  { key: "comm", label: "ارتباط", items: [
    { href: "/sms", label: "پیامک", icon: MessageSquare },
    { href: "/tickets", label: "پشتیبانی و تیکت", icon: LifeBuoy },
    { href: "/surveys", label: "نظرسنجی‌ها", icon: Target },
    { href: "/forms", label: "فرم‌های وب", icon: ClipboardList },
    { href: "/settings/bots", label: "ربات‌ها", icon: Bot },
  ] },
  { key: "customers", label: "مشتریان", items: [
    { href: "/acquisition", label: "جذب مشتری", icon: Magnet },
    { href: "/marketplace", label: "بازارچه", icon: Blocks },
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
  if (it.href === "/settings" && path.startsWith("/settings/bots")) return false;
  if (it.match) return it.match.some((m) => path.startsWith(m)) && !(it.href === "/club-admin" && path.startsWith("/club-admin/in-person"));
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
  { label: "ارتباطات", items: [
    { href: "/settings/sms", label: "تنظیمات پیامک", icon: MessageSquare, desc: "پنل پیامک، قالب‌ها و اعتبار" },
    { href: "/settings/automation", label: "اتوماسیون", icon: Workflow, desc: "برنامه‌های پیگیری و اتوماسیون" },
    { href: "/settings/bots", label: "ربات‌ها", icon: Bot, desc: "ربات تلگرام و بله" },
    { href: "/settings/club", label: "تنظیمات باشگاه", icon: Gift, desc: "سطح‌ها، امتیاز و قواعد باشگاه مشتریان" },
    { href: "/acquisition?tab=calls", label: "کالر آی‌دی", icon: PhoneIncoming, desc: "نمایش پرونده‌ی تماس‌گیرنده هنگام زنگ خوردن" },
    { href: "/acquisition?tab=occasions", label: "مناسبت‌های سازمانی", icon: CalendarHeart, desc: "پیگیری هدیه پیش از نوروز، یلدا و روز کارمند" },
  ] },
  { label: "یکپارچه‌سازی", items: [
    { href: "/settings/sync", label: "همگام‌سازی سفارش‌ها", icon: Copy, desc: "اتصال به ووکامرس و همگام‌سازی موجودی" },
    { href: "/settings/api", label: "API و وبهوک", icon: Link2, desc: "کلید API و اعلان رویدادها به سامانه‌های دیگر" },
    { href: "/settings/accounting", label: "حسابداری", icon: Calculator, desc: "ارسال فاکتور به حسابفا و خروجی سپیدار" },
    { href: "/marketplace", label: "بازارچه", icon: Blocks, desc: "همه‌ی اتصال‌ها و وضعیتشان" },
    { href: "/settings/migration", label: "مهاجرت از دیدار", icon: FileUp, desc: "ورود داده از دیدار" },
  ] },
  { label: "داده", items: [
    { href: "/settings/import", label: "ورود اطلاعات", icon: FileUp, desc: "ورود گروهی اشخاص، شرکت‌ها و معاملات" },
    { href: "/settings/export", label: "خروجی", icon: FileSpreadsheet, desc: "دانلود خروجی‌های آماده‌شده" },
    { href: "/settings/duplicates", label: "موارد تکراری", icon: Copy, desc: "یافتن و ادغام موارد تکراری" },
  ] },
  { label: "امنیت و سوابق", items: [
    { href: "/settings/security", label: "امنیت", icon: ShieldCheck, desc: "رمز عبور، ورود ناموفق و قفل حساب" },
    { href: "/settings/audit", label: "سوابق", icon: History, desc: "تاریخچه تغییرات و ورودها" },
  ] },
];
