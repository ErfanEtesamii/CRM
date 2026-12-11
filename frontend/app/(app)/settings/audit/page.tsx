"use client";
// «سوابق»: reverse-chronological audit timeline with filters and readable diffs.
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { ago, jDateTime } from "@/lib/jalali";
import { Badge, Card, Empty, Select } from "@/components/ui";

const ACTIONS: Record<string, string> = { "": "همه کارها", create: "ایجاد", update: "ویرایش", delete: "حذف", restore: "بازگردانی",
  login: "ورود", login_failed: "ورود ناموفق", permission_change: "تغییر دسترسی", export: "خروجی", import: "ورود اطلاعات" };
const SOURCES: Record<string, string> = { "": "همه منابع", user: "UI", api: "API", automation: "اتوماسیون", sync: "همگام‌سازی", system: "سیستم" };

export default function AuditPage() {
  const [f, setF] = useState({ action: "", actor_type: "", actor_id: "" });
  const users = useQuery({ queryKey: ["users"], queryFn: () => api("/users") });
  const qs = new URLSearchParams(Object.entries(f).filter(([, v]) => v) as [string, string][]).toString();
  const q = useQuery({ queryKey: ["audit", qs], queryFn: () => api(`/audit?${qs}`), refetchInterval: 60_000 });
  return (
    <div className="space-y-4">
      <h1 className="text-xl font-bold">سوابق</h1>
      <div className="flex flex-wrap gap-2">
        <Select value={f.actor_id} onChange={(e) => setF({ ...f, actor_id: e.target.value })}>
          <option value="">همه کاربران</option>{(users.data ?? []).map((u: any) => <option key={u.id} value={u.id}>{u.full_name}</option>)}
        </Select>
        <Select value={f.action} onChange={(e) => setF({ ...f, action: e.target.value })}>
          {Object.entries(ACTIONS).map(([k, l]) => <option key={k} value={k}>{l}</option>)}
        </Select>
        <Select value={f.actor_type} onChange={(e) => setF({ ...f, actor_type: e.target.value })}>
          {Object.entries(SOURCES).map(([k, l]) => <option key={k} value={k}>{l}</option>)}
        </Select>
      </div>
      <Card className="p-0">
        {(q.data ?? []).length === 0 && <Empty title="سابقه‌ای با این فیلترها پیدا نشد" hint="فیلترها را تغییر دهید." />}
        <ol>
          {(q.data ?? []).map((r: any) => (
            <li key={r.id} className="border-b p-4 text-sm">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-medium">{r.sentence}</span>
                <Badge tone="brand">{r.source_badge}</Badge>
                <span className="mr-auto text-xs text-stone-400" title={jDateTime(r.created_at)}>{ago(r.created_at)}</span>
              </div>
              {(r.changes.length > 1 || (r.changes.length > 0 && r.action !== "update")) && (
                <ul className="mt-2 space-y-1 text-stone-600">
                  {r.changes.map((c: any, i: number) => (
                    <li key={i}>{c.label}: <del className="text-red-600">{c.old_display}</del> ← <ins className="text-green-700 no-underline">{c.new_display}</ins></li>
                  ))}
                </ul>
              )}
            </li>
          ))}
        </ol>
      </Card>
    </div>
  );
}
