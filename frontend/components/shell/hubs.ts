// «پنل‌ها»: related pages that used to be scattered, shown under one menu entry with a shared tab bar.
import { Bot, Calculator, ClipboardList, Gift, Inbox, KeyRound, Link2, Magnet, MessageCircle, MessageSquareText, Package, PlugZap, Blocks, Send, Settings2, Store, type LucideIcon } from "lucide-react";

/** `admin` tabs are only offered to users who can change settings. */
export type HubTab = { href: string; label: string; icon: LucideIcon; admin?: boolean };
export type Hub = { key: string; title: string; icon: LucideIcon; tabs: HubTab[] };

export const HUBS: Hub[] = [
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
  { key: "club", title: "باشگاه مشتریان", icon: Gift, tabs: [
    { href: "/club-admin", label: "اعضا و گزارش", icon: Gift },
    { href: "/club-admin/in-person", label: "فروش حضوری", icon: Store },
    { href: "/settings/club", label: "تنظیمات باشگاه", icon: Settings2, admin: true },
  ] },
  { key: "acquisition", title: "جذب مشتری", icon: Magnet, tabs: [
    { href: "/acquisition", label: "کانال‌ها", icon: Magnet },
    { href: "/forms", label: "فرم‌های وب", icon: ClipboardList },
  ] },
];

/** The hub a page belongs to (only the tab pages themselves, not their detail pages). */
export const hubOf = (path: string): Hub | undefined => HUBS.find((h) => h.tabs.some((t) => t.href === path));
export const hubPaths = (key: string): string[] => HUBS.find((h) => h.key === key)!.tabs.map((t) => t.href);
