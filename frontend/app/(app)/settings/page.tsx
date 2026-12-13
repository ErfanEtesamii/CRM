"use client";
import Link from "next/link";
import { useState } from "react";
import { Search } from "lucide-react";
import { SETTINGS_GROUPS } from "@/components/nav";
import { Card, Empty, Input } from "@/components/ui";
import { PageHeader } from "@/components/ui/page-header";

export default function SettingsHub() {
  const [q, setQ] = useState("");
  const groups = SETTINGS_GROUPS.map((g) => ({ ...g, items: g.items.filter((i) => !q.trim() || i.label.includes(q.trim())) })).filter((g) => g.items.length);
  return (
    <div>
      <PageHeader title="تنظیمات" description="کاربران، دسترسی‌ها، پیامک، اتصال‌ها و داده‌ها را از اینجا مدیریت کنید." />
      <div className="relative mb-5 max-w-md">
        <Search size={16} aria-hidden className="absolute right-3 top-3.5 text-hint" />
        <Input aria-label="جستجو در تنظیمات" placeholder="جستجو در تنظیمات…" value={q} onChange={(e) => setQ(e.target.value)} className="pr-9" />
      </div>
      {groups.length === 0 ? <Empty title="تنظیمی با این نام پیدا نشد" hint="بخشی از نام را بنویسید؛ مثلاً «پیامک» یا «کاربران»." /> : (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {groups.map((g) => (
            <Card key={g.label} title={g.label}>
              <ul className="space-y-0.5">
                {g.items.map((i) => <li key={i.href}><Link href={i.href} className="block rounded-md px-2 py-2 text-sm hover:bg-ov hover:text-brand">{i.label}</Link></li>)}
              </ul>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
