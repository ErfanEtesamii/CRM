"use client";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import { Home, Settings, Users, Shield, Eye, UsersRound, History, LogOut, Contact, Copy, FileDown, FileUp, Tags, Handshake, KanbanSquare, ListChecks, CalendarCheck, Shapes, Receipt, Package, Landmark, MessageSquare, MessageSquareText, BarChart3, Target } from "lucide-react";
import { api, hasToken, logout } from "@/lib/api";
import { cn } from "@/components/ui";
import NotificationBell from "@/components/notification-bell";
import GlobalSearch from "@/components/global-search";
import Shortcuts from "@/components/shortcuts";

const NAV = [
  { href: "/", label: "کارهای امروز من", icon: Home },
  { href: "/activities", label: "فعالیت‌ها", icon: CalendarCheck },
  { href: "/deals", label: "معاملات", icon: Handshake },
  { href: "/cases", label: "کارت‌ها", icon: KanbanSquare },
  { href: "/people", label: "اشخاص و شرکت‌ها", icon: Contact },
  { href: "/finance", label: "صورت‌های مالی", icon: Receipt },
  { href: "/analytics", label: "نشانگر", icon: BarChart3 },
  { href: "/analytics/reports/incoming", label: "گزارش‌ها", icon: BarChart3 },
  { href: "/analytics/goals", label: "اهداف", icon: Target },
  { href: "/club-admin", label: "باشگاه مشتریان", icon: Contact },
  { href: "/club-admin/in-person", label: "فروش حضوری", icon: Handshake },
  { href: "/sms", label: "پیامک", icon: MessageSquare },
  { href: "/tickets", label: "پشتیبانی و تیکت", icon: MessageSquareText },
  { href: "/forms", label: "فرم‌های وب", icon: ListChecks },
  { href: "/surveys", label: "نظرسنجی‌ها", icon: Target },
  { href: "/warranty", label: "گارانتی", icon: Shield },
  { href: "/settings/products", label: "محصولات", icon: Package },
  { href: "/settings/billing", label: "تنظیمات مالی", icon: Landmark },
  { href: "/settings/sms", label: "تنظیمات پیامک", icon: MessageSquareText },
  { href: "/settings/automation", label: "اتوماسیون", icon: Settings },
  { href: "/settings/assignment", label: "تخصیص خودکار", icon: UsersRound },
  { href: "/settings/bots", label: "ربات‌ها", icon: MessageSquare },
  { href: "/settings/club", label: "تنظیمات باشگاه", icon: Settings },
  { href: "/settings/sync", label: "همگام‌سازی سفارش‌ها", icon: Package },
  { href: "/settings/api", label: "API و وبهوک", icon: Settings },
  { href: "/settings/migration", label: "مهاجرت از دیدار", icon: FileUp },
  { href: "/settings/users", label: "کاربران", icon: Users },
  { href: "/settings/roles", label: "دسترسی عملیاتی", icon: Settings },
  { href: "/settings/visibility", label: "مجوز مشاهده", icon: Eye },
  { href: "/settings/teams", label: "تیم‌ها", icon: UsersRound },
  { href: "/settings/security", label: "امنیت", icon: Shield },
  { href: "/settings/audit", label: "سوابق", icon: History },
  { href: "/settings/groups", label: "گروه‌بندی", icon: Tags },
  { href: "/settings/lookups", label: "برچسب و دلایل", icon: ListChecks },
  { href: "/settings/activity-types", label: "انواع فعالیت", icon: Shapes },
  { href: "/settings/duplicates", label: "موارد تکراری", icon: Copy },
  { href: "/settings/import", label: "ورود اطلاعات", icon: FileUp },
  { href: "/settings/export", label: "خروجی", icon: FileDown },
];

export default function AppLayout({ children }: { children: ReactNode }) {
  const router = useRouter();
  const path = usePathname();
  const [ready, setReady] = useState(false);
  useEffect(() => {
    if (!hasToken()) router.replace("/login");
    else setReady(true);
  }, [router]);
  const me = useQuery({ queryKey: ["me"], queryFn: () => api("/auth/me"), enabled: ready });
  if (!ready) return null;

  return (
    <div className="flex min-h-screen">
      <aside className="fixed inset-y-0 right-0 hidden w-56 flex-col border-l border-stone-200 bg-white md:flex dark:border-stone-800 dark:bg-stone-900">
        <div className="p-4 text-lg font-bold text-brand">فرازهنر</div>
        <nav className="flex-1 space-y-1 px-2" aria-label="منوی اصلی">
          {NAV.map(({ href, label, icon: Icon }) => (
            <Link key={href} href={href}
              className={cn("flex items-center gap-2 rounded-lg px-3 py-2 text-sm hover:bg-stone-100 dark:hover:bg-stone-800",
                (href === "/" ? path === "/" : path.startsWith(href)) && "bg-brand-soft font-medium text-brand")}>
              <Icon size={18} aria-hidden /> {label}
            </Link>
          ))}
        </nav>
        <button onClick={logout} className="m-2 flex items-center gap-2 rounded-lg px-3 py-2 text-sm text-stone-600 hover:bg-stone-100">
          <LogOut size={18} aria-hidden /> خروج
        </button>
      </aside>
      <div className="flex-1 md:mr-56">
        <header className="sticky top-0 z-30 flex items-center gap-3 border-b border-stone-200 bg-white/90 px-4 py-2 backdrop-blur dark:border-stone-800 dark:bg-stone-900/90">
          <GlobalSearch />
          <Shortcuts />
          <div className="mr-auto flex items-center gap-3">
            <NotificationBell />
            <span className="text-sm text-stone-600">{me.data?.full_name}</span>
          </div>
        </header>
        <main className="p-4 md:p-6">{children}</main>
      </div>
    </div>
  );
}
