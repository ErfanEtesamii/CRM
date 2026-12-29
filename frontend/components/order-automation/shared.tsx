"use client";
// Small pieces shared by the order-automation tabs: source colours, stat tiles, toggles and form fields.
import type { LucideIcon } from "lucide-react";
import { Input, Switch, Tip, cn } from "@/components/ui";

export const SOURCE_COLORS: Record<string, string> = {
  farazhonar: "var(--accent)", digikala: "var(--red-solid)", digikala2: "var(--orange)", digikala_warehouse: "var(--brand)",
  snappshop: "var(--green-deco)", snappshop2: "var(--accent-2)", basalam: "var(--purple)", tapsishop: "var(--blue)", manual: "var(--hint)",
};
export const colorOf = (source: string) => SOURCE_COLORS[source] ?? "var(--brand)";

export function SourceDot({ source }: { source: string }) {
  return <span aria-hidden className="inline-block h-2.5 w-2.5 shrink-0 rounded-full" style={{ background: colorOf(source) }} />;
}

const TILE = {
  brand: "bg-brand-soft text-brand", accent: "bg-warning-soft text-warning", success: "bg-success-soft text-success",
  danger: "bg-danger-soft text-danger", info: "bg-info-soft text-info",
};

export function Stat({ icon: I, label, value, hint, tone = "brand", onClick }: {
  icon: LucideIcon; label: string; value: string; hint?: React.ReactNode; tone?: keyof typeof TILE; onClick?: () => void;
}) {
  const Tag = onClick ? "button" : "div";
  return (
    <Tag onClick={onClick} className={cn("flex w-full items-start gap-3 rounded-2xl border border-line bg-card p-4 text-right shadow-sm",
      onClick && "transition duration-200 hover:-translate-y-0.5 hover:shadow-md")}>
      <span className={cn("flex h-11 w-11 shrink-0 items-center justify-center rounded-xl", TILE[tone])}><I size={22} aria-hidden /></span>
      <span className="min-w-0">
        <span className="block text-xs text-hint">{label}</span>
        <span className="mt-1 block truncate text-xl font-black">{value}</span>
        {hint && <span className="mt-0.5 block text-xs text-hint">{hint}</span>}
      </span>
    </Tag>
  );
}

export type Save = (patch: Record<string, unknown>) => Promise<boolean>;

export function Toggle({ label, hint, warn, checked, onChange }: { label: string; hint?: string; /** stays visible */ warn?: string; checked: boolean; onChange: (v: boolean) => void }) {
  return (
    <div className="flex items-center gap-3 py-1">
      <Switch label={label} checked={checked} onChange={onChange} />
      <span className="text-sm"><Tip passive text={hint}>{label}</Tip>{warn && <span className="block text-xs text-warning">{warn}</span>}</span>
    </div>
  );
}

export function Text({ label, value, onChange, rtl, ...p }: { label: string; value: string | number; onChange: (v: string) => void; placeholder?: string; type?: string; rtl?: boolean }) {
  return <label className="block text-sm"><span className="mb-1 block font-medium text-hint">{label}</span><Input className="w-full" dir={rtl ? "rtl" : "ltr"} autoComplete="off" value={value} onChange={(e) => onChange(e.target.value)} {...p} /></label>;
}

/** Everything an admin can switch on or off on the order-automation and SMS pages. */
export const DASHBOARD_WIDGETS: [string, string][] = [
  ["today", "سفارش امروز"], ["period", "سفارش‌های دوره"], ["revenue", "فروش دوره"], ["average", "میانگین هر سفارش"],
  ["overdue", "پیگیری عقب‌افتاده"], ["tasks", "پیگیری‌های تا آخر امروز"], ["stages", "مسیر سفارش‌های باز"],
  ["daily", "نمودار سفارش‌های روزانه"], ["share", "سهم منبع‌ها"], ["products", "پرفروش‌ترین محصول‌ها"], ["cities", "شهرهای مشتریان"],
];
export const ORDER_ACTIONS: [string, string][] = [
  ["manual", "ثبت سفارش دستی"], ["export", "خروجی اکسل"], ["sms", "پیامک گروهی"], ["move", "تغییر مرحله (تکی و گروهی)"],
];
export const ORDER_FIELDS: [string, string][] = [
  ["phone", "موبایل"], ["city", "شهر"], ["lines", "کالاها"], ["order_id", "شماره سفارش"], ["amount", "مبلغ"], ["pending", "تعداد پیگیری باز"],
];
export const SMS_BUTTONS: [string, string][] = [
  ["send", "ارسال پیامک اول (صف)"], ["demo", "دموی پیامک"], ["names", "تأیید اسم‌ها"], ["edit", "ویرایش گیرنده‌ها"],
  ["status", "وضعیت صف"], ["retry", "ارسال مجدد تأییدنشده‌ها"], ["test", "ارسال تست"], ["clear", "خالی کردن صف"],
];
export const FOLLOWUPS: [string, string][] = [
  ["NEW_CALL", "تماس جدید"], ["SMS1", "پیامک 1"], ["SMS2", "پیامک 2"], ["SHIP", "ارسال محصول"], ["SMS3", "پیامک 3"], ["SATISFACTION_CALL", "تماس رضایت"],
];
