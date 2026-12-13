"use client";
// Club dashboard + member list (SPEC 8.x).
import { useState } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { api, download } from "@/lib/api";
import { faDigits, money } from "@/lib/fa";
import { jDate } from "@/lib/jalali";
import ReactECharts from "echarts-for-react";
import { baseOption, resolveColors, CHART_COLORS } from "@/components/charts/theme";
import { Button, Card, Input, Num } from "@/components/ui";

const pct = (v: number) => `${faDigits(Math.round(v * 100))}٪`;
export default function ClubDashboard() {
  const [days, setDays] = useState(30);
  const [q, setQ] = useState("");
  const d = useQuery<any>({ queryKey: ["club-dash", days], queryFn: () => api(`/club/dashboard?days=${days}`) });
  const ms = useQuery<any>({ queryKey: ["club-members", q], queryFn: () => api(`/club/members?q=${encodeURIComponent(q)}`) });
  const x = d.data;
  const stat = (l: string, v: string) => <Card key={l}><div className="text-xs text-hint">{l}</div><div className="text-lg font-bold">{v}</div></Card>;
  return (
    <div className="space-y-4">
      <div className="flex items-center gap-3"><h1 className="text-xl font-bold">باشگاه مشتریان</h1>
        <select aria-label="بازه" value={days} onChange={(e) => setDays(Number(e.target.value))} className="text-sm">
          {[7, 30, 90, 365].map((n) => <option key={n} value={n}>{faDigits(n)} روز اخیر</option>)}</select>
        <Link href="/club-admin/in-person" className="text-sm text-brand">فروش حضوری</Link>
        <Button variant="ghost" onClick={() => download("/club/liability?format=csv", "club-liability.csv")}>گزارش تعهدات (CSV)</Button></div>
      {x && <>
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          {stat("اعضای فعال", faDigits(x.active_members))}{stat("اعضای جدید", faDigits(x.new_members))}
          {stat("سهم درآمد اعضا", pct(x.member_revenue_share))}{stat("نرخ خرید مجدد (اعضا / غیراعضا)", `${pct(x.repeat_rate_members)} / ${pct(x.repeat_rate_non_members)}`)}
          {stat("امتیاز صادرشده", faDigits(x.points_issued))}{stat("امتیاز مصرف‌شده", faDigits(x.points_redeemed))}
          {stat("امتیاز منقضی", faDigits(x.points_expired))}{stat("نرخ استفاده از کد", pct(x.coupon_redemption_rate))}
        </div>
        <Card className="text-sm"><h2 className="mb-1 font-medium">تعهد باشگاه</h2>
          <p>امتیاز: <Num>{x.liability.points}</Num><span className="mx-1 text-hint">|</span>کیف پول: <Num>{money(x.liability.wallet_rials)}</Num><span className="mx-1 text-hint">|</span>جمع تعهد: <Num>{money(x.liability.total_rials)}</Num></p></Card>
        <Card><h2 className="mb-1 text-sm font-medium">اعضا به تفکیک سطح</h2>
          <ReactECharts style={{ height: 240, width: "100%" }} option={{
            ...baseOption({ legend: true, tooltipTrigger: "item" }),
            series: [{ type: "pie", radius: ["45%", "72%"], data: x.members_by_tier.map((t: any, i: number) => ({ name: t.tier, value: t.count, itemStyle: { color: resolveColors(CHART_COLORS)[i % CHART_COLORS.length] } })),
              label: { formatter: (p: any) => `${p.name}: ${faDigits(p.value)}`, color: "var(--hint)" } }],
          }} /></Card>
        {x.campaigns.length > 0 && <Card className="text-sm"><h2 className="mb-1 font-medium">کمپین‌ها</h2>{x.campaigns.map((c: any) => <div key={c.id} className="flex justify-between border-b py-1"><span>{c.name}</span><span className="text-hint">استفاده <Num>{c.redeemed ?? 0}</Num><span className="mx-1">|</span>درآمد <Num>{money(c.revenue ?? 0)}</Num></span></div>)}</Card>}
      </>}
      <div className="space-y-2"><Input placeholder="جستجوی نام یا شماره عضویت" value={q} onChange={(e) => setQ(e.target.value)} className="max-w-xs" />
        <div className="overflow-x-auto rounded-xl border"><table className="w-full text-sm"><thead className="bg-card text-right text-xs text-hint"><tr>
          {["نام", "شماره عضویت", "سطح", "امتیاز", "کیف پول", "خرید ۱۲ ماه", "آخرین خرید"].map((h) => <th key={h} className="p-2">{h}</th>)}</tr></thead>
          <tbody>{(ms.data?.items ?? []).map((m: any) => <tr key={m.id} className="border-t">
            <td className="p-2"><Link className="text-brand" href={`/club-admin/members/${m.id}`}>{m.name}</Link></td><td className="p-2">{m.member_no}</td><td className="p-2">{m.tier}</td>
            <td className="p-2">{faDigits(m.points_available)}{m.points_pending ? ` (+${faDigits(m.points_pending)})` : ""}</td><td className="p-2">{money(m.wallet_balance)}</td>
            <td className="p-2">{money(m.spend_12m)}</td><td className="p-2">{m.last_purchase_at ? jDate(m.last_purchase_at) : "—"}</td></tr>)}</tbody></table></div></div>
    </div>
  );
}
