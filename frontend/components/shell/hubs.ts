// «پنل‌ها»: related pages that used to be scattered, shown under one menu entry with a shared tab bar.
import { Blocks, Bot, CalendarCheck, Calculator, ClipboardList, Contact, Gift, Handshake, Home, Inbox, KanbanSquare, KeyRound, LifeBuoy, Link2, Magnet, MessageCircle, MessageSquareText, Package, PackageCheck, PlugZap, Repeat, Sparkles, Workflow, Receipt, Send, Settings2, ShieldCheck, StickyNote, Store, Target, type LucideIcon } from "lucide-react";

/** `admin` tabs are only offered to users who can change settings. */
export type HubTab = { href: string; label: string; icon: LucideIcon; admin?: boolean };
export type Hub = { key: string; title: string; icon: LucideIcon; tabs: HubTab[] };

export const HUBS: Hub[] = [
  { key: "today", title: "امروز", icon: Home, tabs: [
    { href: "/today", label: "کارهای من", icon: Home },
    { href: "/activities", label: "فعالیت‌ها", icon: CalendarCheck },
    { href: "/notes", label: "یادداشت‌ها", icon: StickyNote },
  ] },
  { key: "sales", title: "فروش", icon: Handshake, tabs: [
    { href: "/deals", label: "معاملات", icon: Handshake },
    { href: "/cases", label: "کارت‌ها", icon: KanbanSquare },
    { href: "/finance", label: "صورت‌های مالی", icon: Receipt },
  ] },
  { key: "customers", title: "مشتریان", icon: Contact, tabs: [
    { href: "/people", label: "اشخاص و شرکت‌ها", icon: Contact },
    { href: "/club-admin", label: "باشگاه", icon: Gift },
    { href: "/club-admin/in-person", label: "فروش حضوری", icon: Store },
    { href: "/acquisition", label: "جذب مشتری", icon: Magnet },
    { href: "/forms", label: "فرم‌های وب", icon: ClipboardList },
    { href: "/warranty", label: "گارانتی", icon: ShieldCheck },
    { href: "/settings/club", label: "تنظیمات باشگاه", icon: Settings2, admin: true },
  ] },
  { key: "support", title: "پشتیبانی", icon: LifeBuoy, tabs: [
    { href: "/tickets", label: "تیکت‌ها", icon: LifeBuoy },
    { href: "/surveys", label: "نظرسنجی‌ها", icon: Target },
  ] },
  { key: "automation", title: "اتوماسیون", icon: Workflow, tabs: [
    { href: "/order-automation", label: "سفارش‌ها", icon: PackageCheck },
    { href: "/automation", label: "قوانین CRM", icon: Workflow },
    { href: "/automation/cadences", label: "کادنس‌ها", icon: Repeat },
    { href: "/automation/assignment", label: "تخصیص خودکار", icon: Sparkles },
  ] },
  { key: "connections", title: "اتصال‌ها", icon: PlugZap, tabs: [
    { href: "/api-panel", label: "فروشگاه‌ها و کلیدها", icon: KeyRound, admin: true },
    { href: "/order-bots", label: "ربات سفارش‌ها", icon: MessageCircle, admin: true },
    { href: "/settings/bots", label: "ربات‌های تیم", icon: Bot },
    { href: "/settings/api", label: "API و وبهوک", icon: Link2, admin: true },
    { href: "/settings/accounting", label: "حسابداری", icon: Calculator, admin: true },
    { href: "/settings/sync", label: "همگام‌سازی محصول", icon: Package, admin: true },
    { href: "/marketplace", label: "همه‌ی اتصال‌ها", icon: Blocks },
  ] },
  { key: "sms", title: "پیامک", icon: MessageSquareText, tabs: [
    { href: "/sms", label: "صندوق و ارسال", icon: Inbox },
    { href: "/sms/orders", label: "پیامک سفارش‌ها", icon: Send, admin: true },
    { href: "/sms/rules", label: "متن و قواعد سفارش", icon: Settings2, admin: true },
    { href: "/settings/sms", label: "خط‌ها و قالب‌ها", icon: MessageSquareText, admin: true },
  ] },
];

/** The hub a page belongs to (only the tab pages themselves, not their detail pages). */
export const hubOf = (path: string): Hub | undefined => HUBS.find((h) => h.tabs.some((t) => t.href === path));
export const hubPaths = (key: string): string[] => HUBS.find((h) => h.key === key)!.tabs.map((t) => t.href);
