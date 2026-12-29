"use client";
// «بازارچه»: every connection the CRM has, grouped, with its live state and a direct link to set it up.
import { useState } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, Blocks, Bot, Calculator, Code2, MessageSquare, PhoneCall, Plug, Sparkles, Store, Wrench, type LucideIcon } from "lucide-react";
import { api } from "@/lib/api";
import { faDigits } from "@/lib/fa";
import { Badge, Card, CardSkeleton, ErrorState, Glance, Num, cn, Tip } from "@/components/ui";

const GROUP_ICON: Record<string, LucideIcon> = { "هوش مصنوعی": Bot, "جذب مشتری": Sparkles, "وردپرس": Store, "حسابداری": Calculator, "ویپ و تلفن": PhoneCall,
  "پیامک": MessageSquare, "اینتگریشن": Plug, "توسعه‌دهندگان": Code2, "امکانات ویژه": Wrench };

export default function Marketplace() {
  const q = useQuery<any[]>({ queryKey: ["marketplace"], queryFn: () => api("/acquisition/marketplace") });
  const [g, setG] = useState("");
  const rows = q.data ?? [];
  const groups = [...new Set(rows.map((r) => r.group))];
  const on = rows.filter((r) => r.on).length;
  const shown = rows.filter((r) => !g || r.group === g);
  return (
    <div className="space-y-4">
      <Glance title="بازارچه" icon={Blocks} description="اتصال CRM به سایت، حسابداری، تلفن، پیامک و نرم‌افزارهای دیگر؛ همه رایگان و بدون محدودیت پلن."
        groups={rows.length ? [{ tiles: [
          { label: "اتصال", value: <Num>{faDigits(rows.length)}</Num>, icon: Plug, tone: "brand", },
          { label: "فعال", value: <Num>{faDigits(on)}</Num>, icon: Sparkles, tone: "success" },
          { label: "آماده‌ی راه‌اندازی", value: <Num>{faDigits(rows.length - on)}</Num>, icon: Wrench, tone: "warning", zero: rows.length === on },
        ] }] : []} />
      {q.isLoading ? <CardSkeleton n={6} /> : q.isError ? <Card><ErrorState onRetry={() => q.refetch()} /></Card> : <>
        <div className="flex flex-wrap gap-1.5">
          <button onClick={() => setG("")} className={cn("rounded-full border px-3 py-1 text-sm", !g ? "border-accent bg-accent text-on-accent" : "border-line text-hint hover:text-text")}>همه</button>
          {groups.map((x) => <button key={x} onClick={() => setG(x)} className={cn("rounded-full border px-3 py-1 text-sm", g === x ? "border-accent bg-accent text-on-accent" : "border-line text-hint hover:text-text")}>{x}</button>)}
        </div>
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
          {shown.map((r) => { const I = GROUP_ICON[r.group] ?? Plug; return (
            <Link key={r.key} href={r.href} className="flex items-center gap-3 rounded-xl border border-line bg-card px-4 py-3 transition hover:border-accent">
              <span className={cn("shrink-0", r.on ? "text-success" : "text-hint")} aria-hidden><I size={18} /></span>
              <span className="min-w-0 flex-1 truncate text-sm font-bold"><Tip passive text={r.desc}>{r.title}</Tip></span>
              <span className="shrink-0 text-xs text-hint" title={r.status}>{r.on ? "فعال" : "راه‌اندازی"}</span>
            </Link>); })}
        </div>
      </>}
    </div>
  );
}
