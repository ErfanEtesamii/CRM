"use client";
import { useState } from "react";
import Link from "next/link";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, PartyPopper, Phone } from "lucide-react";
import { api } from "@/lib/api";
import { faDigits } from "@/lib/fa";
import { jDateTime } from "@/lib/jalali";
import { Badge, Button, Card, Empty, ListSkeleton, cn, useToast } from "@/components/ui";

export default function Followups() {
  const toast = useToast();
  const qc = useQueryClient();
  const [kind, setKind] = useState("");
  const [busy, setBusy] = useState("");
  const q = useQuery<any[]>({ queryKey: ["ordersync-followups"], queryFn: () => api("/ordersync/followups"), refetchInterval: 30000 });
  if (q.error) return <Empty title="پیگیری‌ها بارگذاری نشد" hint={(q.error as Error).message} />;
  if (!q.data) return <ListSkeleton rows={6} />;
  const kinds = Array.from(new Set(q.data.map((t) => t.title)));
  const rows = q.data.filter((t) => !kind || t.title === kind);

  async function done(t: any) {
    const result = t.requires_result ? prompt("نتیجه‌ی این پیگیری را بنویسید") : null;
    if (t.requires_result && !result) return;
    setBusy(t.id);
    try {
      await api(`/activities/${t.id}/complete`, { method: "POST", json: { result } });
      await qc.invalidateQueries({ queryKey: ["ordersync-followups"] });
      qc.invalidateQueries({ queryKey: ["ordersync-dashboard"] });
      toast.success("انجام شد");
    } catch (e) { toast.error((e as Error).message); } finally { setBusy(""); }
  }

  if (q.data.length === 0) return <Card><Empty icon={<PartyPopper size={22} />} title="تا آخر امروز پیگیری بازی نمانده است" /></Card>;
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap gap-2">
        {["", ...kinds].map((k) => (
          <button key={k} onClick={() => setKind(k)} aria-pressed={kind === k} className={cn("min-h-9 rounded-full px-4 text-sm transition", kind === k ? "bg-accent font-bold text-on-accent" : "bg-ov text-hint hover:bg-ov8")}>
            {k || "همه"} ({faDigits(k ? q.data.filter((t) => t.title === k).length : q.data.length)})
          </button>
        ))}
      </div>
      <ul className="space-y-2">{rows.map((t) => (
        <li key={t.id} className={cn("flex flex-wrap items-center gap-3 rounded-2xl border border-r-4 border-line bg-card p-3 shadow-sm", t.overdue ? "border-r-danger" : "border-r-teal")}>
          <Button variant="outline" loading={busy === t.id} onClick={() => done(t)} aria-label={`انجام شد: ${t.title} برای ${t.item_title}`}><Check size={16} aria-hidden /> انجام شد</Button>
          <div className="min-w-0 flex-1">
            <p className="font-bold">{t.title} <span className="font-normal text-hint">برای {t.person?.name ?? t.item_title}</span></p>
            <p className="text-xs text-hint">{t.source_label}، موعد {jDateTime(t.due_at)}</p>
          </div>
          {t.overdue && <Badge tone="danger">عقب‌افتاده</Badge>}
          {t.person?.phone && <a href={`tel:${t.person.phone}`} className="inline-flex items-center gap-1 text-sm text-brand"><Phone size={14} aria-hidden /><span dir="ltr">{t.person.phone}</span></a>}
          <Link href={`/deals/${t.item_id}`} className="text-sm text-brand">معامله</Link>
        </li>
      ))}</ul>
    </div>
  );
}
