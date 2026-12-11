"use client";
import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { api } from "@/lib/api";
import { Card } from "@/components/ui";
import FilterBuilder from "@/components/filter-builder";
import { useState } from "react";

export default function Home() {
  const me = useQuery({ queryKey: ["me"], queryFn: () => api("/auth/me") });
  const [filter, setFilter] = useState<any>({ op: "and", items: [] });
  return (
    <div className="space-y-6">
      <Card>
        <h1 className="text-xl font-bold">سلام {me.data?.full_name ?? ""}</h1>
        <p className="mt-2 text-sm text-stone-600">
          «کارهای امروز من» بعد از ساخت بخش فعالیت‌ها اینجا نمایش داده می‌شود. فعلاً از منوی کناری کاربران، دسترسی‌ها، تیم‌ها و سوابق را مدیریت کنید.
        </p>
        <div className="mt-3 flex gap-3 text-sm">
          <Link className="text-brand underline" href="/settings/users">مدیریت کاربران</Link>
          <Link className="text-brand underline" href="/settings/audit">دیدن سوابق</Link>
        </div>
      </Card>
      <Card>
        <h2 className="mb-1 font-bold">نمونه سازنده فیلتر</h2>
        <p className="mb-3 text-sm text-stone-500">همین سازنده در فهرست‌ها، گزارش‌ها و اتوماسیون‌ها استفاده می‌شود. اینجا روی فهرست کاربران امتحانش کنید.</p>
        <FilterBuilder entity="user" value={filter} onChange={setFilter} />
        <pre className="ltr mt-3 overflow-auto rounded bg-stone-100 p-2 text-xs dark:bg-stone-800">{JSON.stringify(filter, null, 1)}</pre>
      </Card>
    </div>
  );
}
