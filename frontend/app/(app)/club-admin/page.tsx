"use client";
// Club dashboard + member list (SPEC 8.x).
import { useState } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { Coins, Download, Gift, Hourglass, PiggyBank, Repeat, Store, Ticket, TrendingUp, Trophy, UserPlus, Users, type LucideIcon } from "lucide-react";
import ReactECharts from "echarts-for-react";
import { api, download } from "@/lib/api";
import { faDigits, money } from "@/lib/fa";
import { jDate } from "@/lib/jalali";
import { baseOption, resolveColors, CHART_COLORS } from "@/components/charts/theme";
import { Avatar, Badge, Button, Card, CardSkeleton, Empty, ErrorState, Info, ListSkeleton, Num, SearchInput, Select } from "@/components/ui";
import { PageHeader } from "@/components/ui/page-header";

const pct = (v: number) => `${faDigits(Math.round(v * 100))}٪`;
const RANGES = [7, 30, 90, 365];

function Stat({ icon: Icon, label, value, hint, tone = "brand" }: { icon: LucideIcon; label: string; value: React.ReactNode; hint?: string; tone?: "brand" | "success" | "warning" | "info" }) {
  const t = { brand: "bg-brand-soft text-brand", success: "bg-success-soft text-success", warning: "bg-warning-soft text-warning", info: "bg-info-soft text-info" }[tone];
  return (
    <div className="flex items-start gap-3 rounded-xl border border-line bg-card p-4 shadow-sm">
      <span className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-lg ${t}`} aria-hidden><Icon size={20} /></span>
      <div className="min-w-0">
        <div className="text-xs text-hint">{label}{hint && <Info text={hint} />}</div>
        <div className="mt-0.5 text-xl font-extrabold"><Num>{value}</Num></div>
      </div>
    </div>
  );
}
const Section = ({ title, children }: { title: string; children: React.ReactNode }) => <section className="space-y-2"><h2 className="text-sm font-extrabold text-hint">{title}</h2>{children}</section>;

export default function ClubDashboard() {
  const [days, setDays] = useState(30);
  const [q, setQ] = useState("");
  const d = useQuery<any>({ queryKey: ["club-dash", days], queryFn: () => api(`/club/dashboard?days=${days}`) });
  const ms = useQuery<any>({ queryKey: ["club-members", q], queryFn: () => api(`/club/members?q=${encodeURIComponent(q)}`) });
  const x = d.data;
  const tierTotal = (x?.members_by_tier ?? []).reduce((a: number, t: any) => a + (t.count || 0), 0);
  const colors = resolveColors(CHART_COLORS);
  const members: any[] = ms.data?.items ?? [];
  const noMembers = !!x && x.active_members === 0;

  return (
    <div className="space-y-6">
      <PageHeader title="باشگاه مشتریان" description="وضعیت اعضا، امتیازها، کدهای تخفیف و تعهدات مالی باشگاه در بازه‌ی انتخابی."
        actions={<>
          <Select aria-label="بازه" value={days} onChange={(e) => setDays(Number(e.target.value))}>{RANGES.map((n) => <option key={n} value={n}>{faDigits(n)} روز اخیر</option>)}</Select>
          <Button variant="outline" onClick={() => download("/club/liability?format=csv", "club-liability.csv")}><Download size={16} aria-hidden /> گزارش تعهدات (CSV)</Button>
          <Link href="/club-admin/in-person"><Button><Store size={16} aria-hidden /> ثبت فروش حضوری</Button></Link>
        </>} />

      {d.isLoading && <CardSkeleton n={6} />}
      {d.isError && <Card><ErrorState onRetry={() => d.refetch()} /></Card>}
      {noMembers && <Card tone="flat"><Empty icon={<Gift size={22} />} title="هنوز عضوی در باشگاه نیست"
        hint="مشتری با اولین «فروش حضوری»، یا با دکمه‌ی «عضویت در باشگاه» در صفحه‌ی معامله، عضو می‌شود. قواعد امتیاز و سطح‌ها را در تنظیمات باشگاه ببینید."
        action={<Link href="/club-admin/in-person"><Button>ثبت اولین فروش حضوری</Button></Link>} /></Card>}

      {x && !noMembers && <>
        <Section title="اعضا و درآمد">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
            <Stat icon={Users} label="اعضای فعال" value={faDigits(x.active_members)} />
            <Stat icon={UserPlus} label="اعضای جدید" value={faDigits(x.new_members)} tone="success" hint="کسانی که در بازه‌ی انتخابی عضو شده‌اند." />
            <Stat icon={TrendingUp} label="سهم درآمد اعضا" value={pct(x.member_revenue_share)} tone="info" hint="چند درصد از مبلغ معاملات موفق این بازه را اعضای باشگاه پرداخته‌اند." />
            <Stat icon={Repeat} label="نرخ خرید مجدد (اعضا / غیراعضا)" value={`${pct(x.repeat_rate_members)} / ${pct(x.repeat_rate_non_members)}`} tone="warning" hint="درصد مشتریانی که دست‌کم دو خرید موفق داشته‌اند؛ اعضا در مقابل غیراعضا." />
          </div>
        </Section>

        <Section title="امتیاز و کد تخفیف">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
            <Stat icon={Coins} label="امتیاز صادرشده" value={faDigits(x.points_issued.toLocaleString("en-US"))} tone="success" />
            <Stat icon={Gift} label="امتیاز مصرف‌شده" value={faDigits(x.points_redeemed.toLocaleString("en-US"))} />
            <Stat icon={Hourglass} label="امتیاز منقضی" value={faDigits(x.points_expired.toLocaleString("en-US"))} tone="warning" hint="امتیازهایی که مهلت استفاده‌شان تمام شده است." />
            <Stat icon={Ticket} label="نرخ استفاده از کد" value={pct(x.coupon_redemption_rate)} tone="info" hint="از کدهای تخفیف صادرشده در این بازه، چند درصد استفاده شده است." />
          </div>
        </Section>

        <div className="grid gap-4 lg:grid-cols-2">
          <Card title={<span className="flex items-center gap-2"><PiggyBank size={16} aria-hidden /> تعهد باشگاه <Info text="مجموع چیزی که باشگاه هنوز به اعضا بدهکار است: امتیازهای مصرف‌نشده و موجودی کیف پول." /></span>}>
            <dl className="grid grid-cols-3 gap-3 text-center">
              {[["امتیاز", faDigits(x.liability.points.toLocaleString("en-US"))], ["کیف پول", money(x.liability.wallet_rials)], ["جمع تعهد", money(x.liability.total_rials)]].map(([l, v], i) => (
                <div key={l} className={`rounded-lg p-3 ${i === 2 ? "bg-brand-soft" : "bg-ov"}`}><dt className="text-xs text-hint">{l}</dt><dd className="mt-1 text-sm font-extrabold"><Num>{v}</Num></dd></div>))}
            </dl>
          </Card>
          <Card title="اعضا به تفکیک سطح">
            {tierTotal === 0 ? <Empty title="عضوی با سطح مشخص نیست" hint="سطح‌ها را در تنظیمات باشگاه تعریف کنید." action={<Link href="/settings/club"><Button variant="secondary" size="sm">تنظیمات باشگاه</Button></Link>} /> :
              <ReactECharts style={{ height: 220, width: "100%" }} option={{
                ...baseOption({ legend: true, tooltipTrigger: "item" }),
                series: [{ type: "pie", radius: ["45%", "72%"], data: x.members_by_tier.map((t: any, i: number) => ({ name: t.tier, value: t.count, itemStyle: { color: colors[i % colors.length] } })),
                  label: { formatter: (p: any) => `${p.name}: ${faDigits(p.value)}`, color: "var(--hint)" } }],
              }} />}
          </Card>
        </div>

        {(x.top_members?.length > 0 || x.campaigns?.length > 0) && <div className="grid gap-4 lg:grid-cols-2">
          {x.top_members?.length > 0 && <Card title={<span className="flex items-center gap-2"><Trophy size={16} aria-hidden /> برترین اعضا (خرید ۱۲ ماه)</span>}>
            <ol className="space-y-1 text-sm">{x.top_members.slice(0, 5).map((m: any, i: number) => (
              <li key={m.member_id} className="flex items-center gap-3 rounded-xl px-2 py-2 transition hover:bg-ov">
                <span className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-full text-sm font-black ${i === 0 ? "bg-accent text-on-accent shadow-md" : i < 3 ? "bg-brand-soft text-brand" : "bg-ov text-hint"}`}>{faDigits(i + 1)}</span>
                <Avatar name={m.name} id={m.member_id} size={32} />
                <Link className="min-w-0 flex-1 truncate font-medium hover:text-brand" href={`/club-admin/members/${m.member_id}`}>{m.name}</Link>
                <span className="font-bold"><Num>{money(m.spend_12m)}</Num></span></li>))}</ol></Card>}
          {x.campaigns?.length > 0 && <Card title="کمپین‌ها">
            <ul className="space-y-3 text-sm">{x.campaigns.map((c: any) => { const max = Math.max(1, ...x.campaigns.map((k: any) => k.revenue ?? 0)); return (
              <li key={c.id} className="space-y-1.5 rounded-xl bg-ov p-3">
                <div className="flex items-center justify-between gap-3"><span className="truncate font-bold">{c.name}</span><span className="whitespace-nowrap text-xs text-hint">استفاده <b className="text-text"><Num>{faDigits(c.redeemed ?? 0)}</Num></b></span></div>
                <div className="h-2 overflow-hidden rounded-full bg-ov12"><div className="h-full rounded-full" style={{ width: `${Math.max(3, ((c.revenue ?? 0) / max) * 100)}%`, background: "linear-gradient(270deg, var(--accent), var(--purple))" }} /></div>
                <div className="text-xs text-hint">درآمد: <b className="text-text"><Num>{money(c.revenue ?? 0)}</Num></b></div></li>); })}</ul></Card>}
        </div>}
      </>}

      <section className="space-y-3">
        <div className="flex flex-wrap items-center gap-3"><h2 className="text-lg font-bold">فهرست اعضا</h2>
          <SearchInput placeholder="جستجوی نام یا شماره عضویت" value={q} onChange={(e) => setQ(e.target.value)} onClear={() => setQ("")} className="w-full max-w-xs" /></div>
        {ms.isLoading ? <ListSkeleton rows={4} /> : members.length === 0 ? <Card tone="flat"><Empty title={q ? "عضوی با این مشخصات پیدا نشد" : "فهرست اعضا خالی است"} hint={q ? "نام یا شماره عضویت را دقیق‌تر بنویسید." : undefined} /></Card> :
          <div className="overflow-x-auto rounded-xl border border-line bg-card shadow-sm"><table className="w-full text-sm"><thead className="bg-card2 text-right text-xs text-hint"><tr>
            {["نام", "شماره عضویت", "سطح", "امتیاز", "کیف پول", "خرید ۱۲ ماه", "آخرین خرید"].map((h) => <th key={h} className="whitespace-nowrap p-3 font-bold">{h}</th>)}</tr></thead>
            <tbody>{members.map((m: any) => <tr key={m.id} className="border-t border-line hover:bg-ov">
              <td className="p-3"><Link className="flex items-center gap-2.5 font-bold hover:text-brand" href={`/club-admin/members/${m.id}`}><Avatar name={m.name} id={m.id} size={30} />{m.name}</Link></td>
              <td className="p-3"><Num>{m.member_no}</Num></td><td className="p-3">{m.tier ? <Badge tone="brand">{m.tier}</Badge> : "—"}</td>
              <td className="p-3"><Num>{faDigits(m.points_available)}</Num>{m.points_pending ? <span className="text-xs text-hint"> (+{faDigits(m.points_pending)} در انتظار)</span> : null}</td>
              <td className="p-3"><Num>{money(m.wallet_balance)}</Num></td><td className="p-3"><Num>{money(m.spend_12m)}</Num></td>
              <td className="p-3 text-hint">{m.last_purchase_at ? jDate(m.last_purchase_at) : "—"}</td></tr>)}</tbody></table></div>}
      </section>
    </div>
  );
}
