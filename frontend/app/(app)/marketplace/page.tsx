"use client";
// «بازارچه»: every connection the CRM has, grouped, with its live state and a direct link to set it up.
import { useState } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, Blocks, Bot, Calculator, Code2, MessageSquare, PhoneCall, Plug, Sparkles, Store, Wrench, type LucideIcon } from "lucide-react";
import { api } from "@/lib/api";
import { faDigits } from "@/lib/fa";
import { Badge, Card, CardSkeleton, ErrorState, Glance, Num, cn } from "@/components/ui";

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
          { label: "اتصال", value: <Num>{faDigits(rows.length)}</Num>, icon: Plug, tone: "brand", onClick: () => setG(""), selected: !g },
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
            <Link key={r.key} href={r.href} className="group flex flex-col gap-2 rounded-2xl border border-line bg-card p-4 shadow-sm transition hover:-translate-y-0.5 hover:border-accent hover:shadow-lift">
              <div className="flex items-start gap-3">
                <span className={cn("flex h-10 w-10 shrink-0 items-center justify-center rounded-xl", r.on ? "bg-success-soft text-success" : "bg-ov text-hint")} aria-hidden><I size={19} /></span>
                <div className="min-w-0 flex-1"><div className="text-[11px] font-bold text-hint">{r.group}</div><h3 className="font-extrabold leading-tight">{r.title}</h3></div>
                <Badge tone={r.on ? "success" : "neutral"} dot>{r.on ? "فعال" : "خاموش"}</Badge>
              </div>
              <p className="text-xs leading-6 text-hint">{r.desc}</p>
              <div className="mt-auto flex items-center gap-2 border-t border-line pt-2 text-xs"><span className="min-w-0 flex-1 truncate">{r.status}</span><span className="inline-flex items-center gap-1 font-bold text-brand">{r.on ? "تنظیمات" : "راه‌اندازی"} <ArrowLeft size={13} className="transition group-hover:-translate-x-0.5" /></span></div>
            </Link>); })}
        </div>
      </>}
    </div>
  );
}
