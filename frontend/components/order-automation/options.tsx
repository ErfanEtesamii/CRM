"use client";
import { useState } from "react";
import { Button, Card, Select, Textarea, useToast } from "@/components/ui";
import { faDigits } from "@/lib/fa";
import { Text, Toggle, type Save } from "./shared";

export default function Options({ s, users, save }: { s: any; users: { id: string; name: string }[]; save: Save }) {
  const [v, setV] = useState({ poll_interval: String(s.poll_interval), dry_run: s.dry_run, deal_poll: s.deal_poll, digikala_warehouse: s.digikala_warehouse, owner_id: s.owner_id });
  const [extra, setExtra] = useState(Object.entries(s.extra_env).map(([k, val]) => `${k}=${val}`).join("\n"));
  const toast = useToast();
  async function submit() {
    const extra_env: Record<string, string> = {};
    for (const line of extra.split("\n").map((l) => l.trim()).filter(Boolean)) {
      const i = line.indexOf("=");
      if (i < 1) { toast.error(`خط نامعتبر: ${line}`); return; }
      extra_env[line.slice(0, i).trim()] = line.slice(i + 1).trim();
    }
    await save({ ...v, poll_interval: Number(v.poll_interval) || 120, extra_env });
  }
  return (
    <Card title="رفتار اتوماسیون" className="max-w-3xl space-y-3"
      summary={`بررسی هر ${faDigits(s.poll_interval)} ثانیه${s.dry_run ? "، اجرای آزمایشی روشن" : ""}${s.digikala_warehouse ? "، انبار دیجی‌کالا روشن" : ""}`}>
      <Toggle label="اعلان معاملات دستی" hint="معامله‌هایی که دستی در کاریز سفارشات ثبت می‌شوند هم در ربات اعلام شوند." checked={v.deal_poll} onChange={(deal_poll) => setV({ ...v, deal_poll })} />
      <Toggle label="ارسال به انبار دیجی‌کالا" checked={v.digikala_warehouse} onChange={(digikala_warehouse) => setV({ ...v, digikala_warehouse })} />
      <Toggle label="اجرای آزمایشی" hint="سفارش‌ها خوانده می‌شوند ولی چیزی ثبت نمی‌شود." checked={v.dry_run} onChange={(dry_run) => setV({ ...v, dry_run })} />
      <div className="grid gap-2 sm:grid-cols-2">
        <Text label="فاصله‌ی بررسی سفارش‌ها (ثانیه)" value={v.poll_interval} onChange={(poll_interval) => setV({ ...v, poll_interval })} />
        <label className="block text-sm"><span className="mb-1 block font-medium text-hint">مسئول سفارش‌ها</span>
          <Select className="w-full" value={v.owner_id} onChange={(e) => setV({ ...v, owner_id: e.target.value })}><option value="">مالک سیستم</option>{users.map((u) => <option key={u.id} value={u.id}>{u.name}</option>)}</Select></label>
      </div>
      <label className="block text-sm"><span className="mb-1 block font-medium text-hint">تنظیمات پیشرفته (هر خط یک متغیر)</span>
        <Textarea dir="ltr" rows={4} value={extra} onChange={(e) => setExtra(e.target.value)} placeholder="CUSTOMER_SMS_MAX_PER_CYCLE=3" /></label>
      <Button onClick={submit}>ذخیره</Button>
    </Card>
  );
}
