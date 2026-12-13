"use client";
import Link from "next/link";
import { useState } from "react";
import { SETTINGS_GROUPS } from "@/components/nav";
import { Card, Empty, SearchInput } from "@/components/ui";
import { PageHeader } from "@/components/ui/page-header";

export default function SettingsHub() {
  const [q, setQ] = useState("");
  const groups = SETTINGS_GROUPS.map((g) => ({ ...g, items: g.items.filter((i) => !q.trim() || i.label.includes(q.trim())) })).filter((g) => g.items.length);
  return (
    <div>
      <PageHeader title="تنظیمات" description="کاربران، دسترسی‌ها، پیامک، اتصال‌ها و داده‌ها را از اینجا مدیریت کنید." />
      <div className="mb-5 max-w-md">
        <SearchInput aria-label="جستجو در تنظیمات" placeholder="جستجو در تنظیمات…" value={q} onChange={(e) => setQ(e.target.value)} onClear={() => setQ("")} />
      </div>
      {groups.length === 0 ? <Empty title="تنظیمی با این نام پیدا نشد" hint="بخشی از نام را بنویسید؛ مثلاً «پیامک» یا «کاربران»." /> : (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {groups.map((g) => (
            <Card key={g.label} title={g.label}>
              <ul className="space-y-0.5">
                {g.items.map((i) => (
                  <li key={i.href}>
                    <Link href={i.href} className="flex items-center gap-3 rounded-md px-2 py-2 text-sm hover:bg-ov hover:text-brand">
                      <i.icon size={20} className="shrink-0 text-hint" aria-hidden />
                      <span className="min-w-0 flex-1">
                        <span className="block font-medium">{i.label}</span>
                        <span className="block truncate text-xs text-hint">{i.desc}</span>
                      </span>
                    </Link>
                  </li>
                ))}
              </ul>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
