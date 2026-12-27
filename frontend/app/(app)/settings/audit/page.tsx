"use client";
// «سوابق»: reverse-chronological audit timeline with filters and readable diffs.
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { ago, jDateTime } from "@/lib/jalali";
import { Badge, Card, Empty, Select } from "@/components/ui";
import { PageHeader } from "@/components/ui/page-header";

const ACTIONS: Record<string, string> = { "": "همه کارها", create: "ایجاد", update: "ویرایش", delete: "حذف", restore: "بازگردانی",
  login: "ورود", login_failed: "ورود ناموفق", permission_change: "تغییر دسترسی", export: "خروجی", import: "ورود اطلاعات" };
const DOT: Record<string, string> = { create: "var(--green-deco)", update: "var(--purple)", delete: "var(--red-solid)", restore: "var(--accent-2)", login: "var(--brand)", login_failed: "var(--red-solid)", permission_change: "var(--accent)", export: "var(--accent-2)", import: "var(--accent-2)" };
const SOURCES: Record<string, string> = { "": "همه منابع", user: "UI", api: "API", automation: "اتوماسیون", sync: "همگام‌سازی", system: "سیستم" };

export default function AuditPage() {
  const [f, setF] = useState({ action: "", actor_type: "", actor_id: "" });
  const users = useQuery({ queryKey: ["users"], queryFn: () => api("/users") });
  const qs = new URLSearchParams(Object.entries(f).filter(([, v]) => v) as [string, string][]).toString();
  const q = useQuery({ queryKey: ["audit", qs], queryFn: () => api(`/audit?${qs}`), refetchInterval: 60_000 });
  return (
    <div className="space-y-4">
      <PageHeader title="سوابق" description="گزارش زمانی همه‌ی کارهای انجام‌شده در سامانه: چه کسی، چه چیزی را، کی و از کجا تغییر داد." />
      <div className="flex flex-wrap gap-2 rounded-2xl border border-line bg-card p-3 shadow-sm">
        <Select value={f.actor_id} onChange={(e) => setF({ ...f, actor_id: e.target.value })}>
          <option value="">همه کاربران</option>{(users.data ?? []).map((u: any) => <option key={u.id} value={u.id}>{u.full_name}{u.deleted_at ? " (حذف‌شده)" : ""}</option>)}
        </Select>
        <Select value={f.action} onChange={(e) => setF({ ...f, action: e.target.value })}>
          {Object.entries(ACTIONS).map(([k, l]) => <option key={k} value={k}>{l}</option>)}
        </Select>
        <Select value={f.actor_type} onChange={(e) => setF({ ...f, actor_type: e.target.value })}>
          {Object.entries(SOURCES).map(([k, l]) => <option key={k} value={k}>{l}</option>)}
        </Select>
      </div>
      <Card className="overflow-hidden p-0">
        {(q.data ?? []).length === 0 && <Empty title="سابقه‌ای با این فیلترها پیدا نشد" hint="فیلترها را تغییر دهید." />}
        <ol>
          {(q.data ?? []).map((r: any) => (
            <li key={r.id} className="flex gap-3 border-b border-line p-4 text-sm transition hover:bg-ov">
              <span className="mt-1.5 h-3 w-3 shrink-0 rounded-full ring-4 ring-card2" style={{ background: DOT[r.action] ?? "var(--hint)" }} aria-hidden />
              <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-bold">{r.sentence}</span>
                <Badge tone="brand">{r.source_badge}</Badge>
                <span className="mr-auto text-xs text-hint" title={jDateTime(r.created_at)}>{ago(r.created_at)}</span>
              </div>
              {(r.changes.length > 1 || (r.changes.length > 0 && r.action !== "update")) && (
                <ul className="mt-2 space-y-1 rounded-xl bg-ov p-3 text-xs text-hint">
                  {r.changes.map((c: any, i: number) => (
                    <li key={i}>{c.label}: <del className="text-danger">{c.old_display}</del> ← <ins className="text-success no-underline">{c.new_display}</ins></li>
                  ))}
                </ul>
              )}
              </div>
            </li>
          ))}
        </ol>
      </Card>
    </div>
  );
}
