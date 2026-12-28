"use client";
// Health of every marketplace connection and the engine log.
import { useState } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { api } from "@/lib/api";
import { faDigits } from "@/lib/fa";
import { jDateTime } from "@/lib/jalali";
import { Badge, Button, Card, Input, ListSkeleton, Select, cn } from "@/components/ui";
import { colorOf } from "./shared";

function state(s: any, running: boolean): [string, "neutral" | "success" | "warning" | "danger"] {
  if (!s.enabled) return ["خاموش", "neutral"];
  if (s.missing.length) return ["ناقص", "warning"];
  if (s.last_error) return ["خطا دارد", "danger"];
  return running ? ["روشن", "success"] : ["آماده", "warning"];
}

function Log({ text }: { text: string }) {
  const [level, setLevel] = useState("");
  const [find, setFind] = useState("");
  const lines = text.split("\n").filter((l) => (!level || l.includes(`| ${level}`)) && (!find || l.toLowerCase().includes(find.toLowerCase())));
  function save() {
    const url = URL.createObjectURL(new Blob([text], { type: "text/plain;charset=utf-8" }));
    const a = document.createElement("a"); a.href = url; a.download = "order-automation.log"; a.click(); setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  return (
    <Card title="گزارش اجرای سرویس" className="space-y-2">
      <div className="flex flex-wrap gap-2">
        <Select aria-label="نوع پیام" value={level} onChange={(e) => setLevel(e.target.value)}><option value="">همه</option><option value="ERROR">فقط خطاها</option><option value="WARNING">فقط هشدارها</option></Select>
        <Input aria-label="جستجو در گزارش" className="min-w-[10rem] flex-1" placeholder="جستجو در گزارش" value={find} onChange={(e) => setFind(e.target.value)} />
        <Button variant="outline" onClick={save} disabled={!text}><Download size={16} aria-hidden /> دریافت</Button>
      </div>
      <pre dir="ltr" className="max-h-96 overflow-auto whitespace-pre-wrap rounded-xl bg-ov p-3 text-left font-mono text-[11px] leading-5">
        {lines.length ? lines.map((l, i) => <div key={i} className={cn(l.includes("| ERROR") && "text-danger", l.includes("| WARNING") && "text-warning")}>{l}</div>) : "—"}
      </pre>
    </Card>
  );
}

export default function Sources({ status }: { status: any }) {
  const q = useQuery<any[]>({ queryKey: ["ordersync-sources"], queryFn: () => api("/ordersync/sources"), refetchInterval: 10000 });
  if (!q.data) return <ListSkeleton rows={6} />;
  return (
    <div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">{q.data.map((s) => {
        const [label, tone] = state(s, !!status?.running);
        return (
          <div key={s.source} className="space-y-2 rounded-2xl border border-t-4 border-line bg-card p-4 shadow-sm" style={{ borderTopColor: colorOf(s.source) }}>
            <div className="flex items-center justify-between gap-2"><b className="truncate text-sm">{s.title}</b><Badge tone={tone} dot>{label}</Badge></div>
            <p className="text-2xl font-black">{faDigits(s.count)} <span className="text-xs font-normal text-hint">سفارش</span></p>
            <p className="text-xs text-hint">آخرین: {s.last_at ? jDateTime(s.last_at) : "هنوز نیامده"}</p>
            {s.enabled && s.missing.length > 0 && <p className="text-xs text-warning">کم دارد: {s.missing.join("، ")}</p>}
            {s.enabled && s.last_error && <p dir="ltr" title={s.last_error} className="line-clamp-3 break-all text-left font-mono text-[10px] text-danger">{s.last_error}</p>}
            {(!s.enabled || s.missing.length > 0) && <Link href="/api-panel" className="inline-block text-sm text-brand">تنظیم در اتصال‌ها</Link>}
          </div>
        );
      })}</div>
      <Log text={status?.log ?? ""} />
    </div>
  );
}
