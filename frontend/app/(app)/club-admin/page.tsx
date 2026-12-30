"use client";
// Club dashboard + member list (SPEC 8.x).
import { useEffect, useState } from "react";
import Link from "next/link";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Coins, Download, Gift, Hourglass, PiggyBank, Repeat, Store, Ticket, TrendingUp, Trophy, UserPlus, Users, type LucideIcon } from "lucide-react";
import ReactECharts from "echarts-for-react";
import { api, download } from "@/lib/api";
import { faDigits, money, toAsciiDigits } from "@/lib/fa";
import { jDate } from "@/lib/jalali";
import { baseOption, resolveColors, CHART_COLORS } from "@/components/charts/theme";
import { Avatar, Badge, Button, Card, CardSkeleton, Empty, ErrorState, Glance, Info, ListSkeleton, Num, Input, JalaliDateInput, SearchInput, Select , Panel, Toolbar } from "@/components/ui";

const pct = (v: number) => `${faDigits(Math.round(v * 100))}٪`;
const RANGES = [7, 30, 90, 365];
const NO_FILTER = { segment: "", tier: "", from: "", to: "", min: "", max: "", omin: "", omax: "", idle: "", month: "" };
const MONTHS = ["فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور", "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند"];
/** amount typed in Toman (Persian or Latin digits, with separators) -> digits only */
const digits = (v: string) => toAsciiDigits(v).replace(/\D/g, "");
const grouped = (v: string) => (v ? faDigits(Number(v).toLocaleString("en-US").replace(/,/g, "٬")) : "");

const Section = ({ title, children }: { title: string; children: React.ReactNode }) => <section className="space-y-2"><h2 className="text-sm font-extrabold text-hint">{title}</h2>{children}</section>;

export default function ClubDashboard() {
  const [days, setDays] = useState(30);
  const [q, setQ] = useState("");
  const d = useQuery<any>({ queryKey: ["club-dash", days], queryFn: () => api(`/club/dashboard?days=${days}`) });
  const [f, setF] = useState(NO_FILTER);
  const [page, setPage] = useState(1);
  const set = (k: keyof typeof NO_FILTER, v: string) => setF((old) => ({ ...old, [k]: v }));
  useEffect(() => setPage(1), [q, f]);
  const params = new URLSearchParams({ q, page: String(page) });
  if (f.tier) params.set("tier_id", f.tier);
  if (f.from) params.set("date_from", f.from);
  if (f.to) params.set("date_to", f.to);
  if (f.min) params.set("min_amount", String(Number(f.min) * 10));   // API speaks Rials
  if (f.max) params.set("max_amount", String(Number(f.max) * 10));
  if (f.segment) params.set("segment", f.segment);
  if (f.omin) params.set("min_orders", f.omin);
  if (f.omax) params.set("max_orders", f.omax);
  if (Number(f.idle) > 0) params.set("inactive_days", f.idle);
  if (f.month) params.set("birth_month", f.month);
  const ms = useQuery<any>({ queryKey: ["club-members", params.toString()], queryFn: () => api(`/club/members?${params}`), placeholderData: keepPreviousData });
  const total: number = ms.data?.total ?? 0;
  const pages = Math.max(1, Math.ceil(total / (ms.data?.page_size ?? 50)));
  const tierList: any[] = ms.data?.tiers ?? [];
  const ranged = !!(f.from || f.to);
  const filtered = Object.values(f).some(Boolean);
  const segments: any[] = ms.data?.segments ?? [];
  const x = d.data;
  const tierTotal = (x?.members_by_tier ?? []).reduce((a: number, t: any) => a + (t.count || 0), 0);
  const colors = resolveColors(CHART_COLORS);
  const members: any[] = ms.data?.items ?? [];
  const noMembers = !!x && x.active_members === 0;

  return (
    <div className="space-y-4">
      <Glance strip title="باشگاه مشتریان" description="اعضا، امتیاز، کد تخفیف و تعهدات در بازه‌ی انتخابی." icon={Gift} actions={<>
          <Select aria-label="بازه" value={days} onChange={(e) => setDays(Number(e.target.value))}>{RANGES.map((n) => <option key={n} value={n}>{faDigits(n)} روز اخیر</option>)}</Select>
          <Button variant="outline" onClick={() => download("/club/liability?format=csv", "club-liability.csv")}><Download size={16} aria-hidden /> گزارش تعهدات (CSV)</Button>
          <Link href="/club-admin/in-person"><Button><Store size={16} aria-hidden /> ثبت فروش حضوری</Button></Link>
        </>}
        groups={x && !noMembers ? [
          { caption: "اعضا و درآمد", tiles: [
            { label: "اعضای فعال", value: <Num>{faDigits(x.active_members)}</Num>, icon: Users, tone: "brand", zero: !x.active_members },
            { label: "عضو جدید", value: <Num>{faDigits(x.new_members)}</Num>, icon: UserPlus, tone: "success", zero: !x.new_members },
            { label: "سهم درآمد", value: <Num>{pct(x.member_revenue_share)}</Num>, icon: TrendingUp, tone: "info", zero: !x.member_revenue_share },
            { label: "خرید مجدد", value: <Num>{`${pct(x.repeat_rate_members)} / ${pct(x.repeat_rate_non_members)}`}</Num>, icon: Repeat, tone: "warning" },
          ] },
          { caption: "امتیاز و کد", tiles: [
            { label: "امتیاز صادرشده", value: <Num>{faDigits(x.points_issued.toLocaleString("en-US"))}</Num>, icon: Coins, tone: "success", zero: !x.points_issued },
            { label: "مصرف‌شده", value: <Num>{faDigits(x.points_redeemed.toLocaleString("en-US"))}</Num>, icon: Gift, tone: "neutral", zero: !x.points_redeemed },
            { label: "منقضی", value: <Num>{faDigits(x.points_expired.toLocaleString("en-US"))}</Num>, icon: Hourglass, tone: "warning", zero: !x.points_expired },
            { label: "مصرف کد", value: <Num>{pct(x.coupon_redemption_rate)}</Num>, icon: Ticket, tone: "info", zero: !x.coupon_redemption_rate },
          ] },
        ] : []} />

      {d.isLoading && <CardSkeleton n={6} />}
      {d.isError && <Card><ErrorState onRetry={() => d.refetch()} /></Card>}
      {noMembers && <Card tone="flat"><Empty icon={<Gift size={22} />} title="هنوز عضوی در باشگاه نیست"
        hint="مشتری با اولین «فروش حضوری»، یا با دکمه‌ی «عضویت در باشگاه» در صفحه‌ی معامله، عضو می‌شود. قواعد امتیاز و سطح‌ها را در تنظیمات باشگاه ببینید."
        action={<Link href="/club-admin/in-person"><Button>ثبت اولین فروش حضوری</Button></Link>} /></Card>}

      {x && !noMembers && <>
        <div className="grid items-start gap-4 lg:grid-cols-2">
          <div className="space-y-4">
          <Card title={<span className="flex items-center gap-2"><PiggyBank size={16} aria-hidden /> تعهد باشگاه <Info text="مجموع چیزی که باشگاه هنوز به اعضا بدهکار است: امتیازهای مصرف‌نشده و موجودی کیف پول." /></span>}>
            <dl className="grid grid-cols-3 divide-x divide-x-reverse divide-line">
              {[["امتیاز", faDigits(x.liability.points.toLocaleString("en-US"))], ["کیف پول", money(x.liability.wallet_rials)], ["جمع تعهد", money(x.liability.total_rials)]].map(([l, v], i) => (
                <div key={l} className="px-4 first:ps-0"><dt className="text-xs text-hint">{l}</dt><dd className="mt-1 text-sm font-extrabold"><Num>{v}</Num></dd></div>))}
            </dl>
          </Card>
          {x.top_members?.length > 0 && <Card title={<span className="flex items-center gap-2"><Trophy size={16} aria-hidden /> برترین اعضا (خرید ۱۲ ماه)</span>}>
            <ol className="space-y-1 text-sm">{x.top_members.slice(0, 5).map((m: any, i: number) => (
              <li key={m.member_id} className="flex items-center gap-3 rounded-md px-1 py-1.5 transition hover:bg-ov">
                <span className={`flex w-5 shrink-0 justify-center text-sm font-bold text-hint`}>{faDigits(i + 1)}</span>
                <Avatar name={m.name} id={m.member_id} size={32} />
                <Link className="min-w-0 flex-1 truncate font-medium hover:text-brand" href={`/club-admin/members/${m.member_id}`}>{m.name}</Link>
                <span className="font-bold"><Num>{money(m.spend_12m)}</Num></span></li>))}</ol></Card>}
          </div>
          <div className="space-y-4">
          <Card title="اعضا به تفکیک سطح">
            {tierTotal === 0 ? <Empty title="عضوی با سطح مشخص نیست" tip="سطح‌ها را در تنظیمات باشگاه تعریف کنید." action={<Link href="/settings/club"><Button variant="secondary" size="sm">تنظیمات باشگاه</Button></Link>} /> :
              <ReactECharts style={{ height: 220, width: "100%" }} option={{
                ...baseOption({ legend: true, tooltipTrigger: "item" }),
                tooltip: { trigger: "item", formatter: (p: any) => `${p.name}: ${faDigits(p.value)} (${faDigits(Math.round(p.percent))}٪)` },
                series: [{ type: "pie", radius: ["45%", "72%"], avoidLabelOverlap: true,
                  data: x.members_by_tier.map((t: any, i: number) => ({ name: t.tier, value: t.count, itemStyle: { color: colors[i % colors.length] } })),
                  label: { show: false, position: "center" }, labelLine: { show: false },
                  emphasis: { label: { show: true, formatter: (p: any) => `${p.name}\n${faDigits(p.value)}`, fontWeight: 800, fontSize: 14, color: "var(--text)" } } }],
              }} />}
          </Card>
          {x.campaigns?.length > 0 && <Card title="کمپین‌ها">
            <ul className="-my-2 divide-y divide-line text-sm">{x.campaigns.map((c: any) => { const max = Math.max(1, ...x.campaigns.map((k: any) => k.revenue ?? 0)); return (
              <li key={c.id} className="space-y-1.5 py-2.5">
                <div className="flex items-center justify-between gap-3"><span className="truncate font-bold">{c.name}</span><span className="whitespace-nowrap text-xs text-hint">استفاده <b className="text-text"><Num>{faDigits(c.redeemed ?? 0)}</Num></b></span></div>
                <div className="h-2 overflow-hidden rounded-full bg-ov12"><div className="h-full rounded-full" style={{ width: `${Math.max(3, ((c.revenue ?? 0) / max) * 100)}%`, background: "var(--accent)" }} /></div>
                <div className="text-xs text-hint">درآمد: <b className="text-text"><Num>{money(c.revenue ?? 0)}</Num></b></div></li>); })}</ul></Card>}
          </div>
        </div>
      </>}

      <section className="space-y-3">
        <div className="flex flex-wrap items-center gap-3"><h2 className="text-lg font-bold">فهرست اعضا</h2>
          <SearchInput placeholder="جستجوی نام یا شماره عضویت" value={q} onChange={(e) => setQ(e.target.value)} onClear={() => setQ("")} className="w-full max-w-xs" />
          {ms.data && <span className="text-sm text-hint">{faDigits(total)} عضو</span>}</div>
        <div className="flex flex-wrap gap-2" role="group" aria-label="فیلتر گروه مشتری">
          {[{ key: "", label: "همه‌ی گروه‌ها", count: segments.reduce((a, s) => a + s.count, 0) }, ...segments].map((s) => <Button key={s.key} size="sm" variant={f.segment === s.key ? "primary" : "outline"} aria-pressed={f.segment === s.key}
            onClick={() => setF((old) => ({ ...old, segment: s.key, tier: "" }))}>{s.label} ({faDigits(s.count)})</Button>)}
        </div>
        <div className="flex flex-wrap gap-2" role="group" aria-label="فیلتر سطح">
          <Button size="sm" variant={f.tier ? "outline" : "primary"} aria-pressed={!f.tier} onClick={() => set("tier", "")}>همه ({faDigits(tierList.reduce((a, t) => a + t.count, 0))})</Button>
          {tierList.filter((t) => !f.segment || (f.segment === "b2b") === (t.segment === "b2b")).map((t) => <Button key={t.id} size="sm" variant={f.tier === t.id ? "primary" : "outline"} aria-pressed={f.tier === t.id} onClick={() => set("tier", t.id)}>{t.name} ({faDigits(t.count)})</Button>)}
        </div>
        <Panel>
        <Toolbar className="items-end gap-3">
          {([["from", "تاریخ خرید از"], ["to", "تاریخ خرید تا"]] as const).map(([k, l]) => <div key={k} className="w-40"><span className="mb-1 block text-xs text-hint">{l}</span>
            <JalaliDateInput ariaLabel={l} value={f[k]} onChange={(v) => set(k, v)} clearable /></div>)}
          {([["min", "مبلغ خرید از (تومان)"], ["max", "مبلغ خرید تا (تومان)"]] as const).map(([k, l]) => <label key={k} className="w-44"><span className="mb-1 block text-xs text-hint">{l}</span>
            <Input inputMode="numeric" dir="ltr" value={grouped(f[k])} onChange={(e) => set(k, digits(e.target.value))} /></label>)}
          {([["omin", "تعداد خرید از"], ["omax", "تعداد خرید تا"], ["idle", "بدون خرید (روز)"]] as const).map(([k, l]) => <label key={k} className="w-32"><span className="mb-1 block text-xs text-hint">{l}</span>
            <Input inputMode="numeric" dir="ltr" value={faDigits(f[k])} onChange={(e) => set(k, digits(e.target.value))} /></label>)}
          <label className="w-36"><span className="mb-1 block text-xs text-hint">ماه تولد</span>
            <Select aria-label="ماه تولد" value={f.month} onChange={(e) => set("month", e.target.value)}><option value="">همه</option>{MONTHS.map((m, i) => <option key={m} value={i + 1}>{m}</option>)}</Select></label>
          {filtered && <Button variant="outline" onClick={() => setF(NO_FILTER)}>حذف فیلترها</Button>}
        </Toolbar>
        {ms.isLoading ? <div className="p-4"><ListSkeleton rows={4} /></div> : members.length === 0 ? <div><Empty title={q || filtered ? "عضوی با این مشخصات پیدا نشد" : "فهرست اعضا خالی است"} tip={filtered ? "فیلترها را تغییر دهید یا حذف کنید." : q ? "نام یا شماره عضویت را دقیق‌تر بنویسید." : undefined} /></div> :
          <div className="overflow-x-auto"><table className="w-full text-sm"><thead className="bg-card2 text-right text-xs text-hint"><tr>
            {["نام", "شماره عضویت", "گروه", "سطح", "امتیاز", "کیف پول", ranged ? "خرید در بازه" : "خرید ۱۲ ماه", ranged ? "آخرین خرید در بازه" : "آخرین خرید"].map((h) => <th key={h} className="whitespace-nowrap p-3 font-bold">{h}</th>)}</tr></thead>
            <tbody>{members.map((m: any) => <tr key={m.id} className="border-t border-line hover:bg-ov">
              <td className="p-3"><Link className="flex items-center gap-2.5 font-bold hover:text-brand" href={`/club-admin/members/${m.id}`}><Avatar name={m.name} id={m.id} size={30} />{m.name}</Link></td>
              <td className="p-3"><Num>{m.member_no}</Num></td><td className="whitespace-nowrap p-3">{m.segment_label}</td><td className="p-3">{m.tier ? <Badge tone="brand">{m.tier}</Badge> : "—"}</td>
              <td className="p-3"><Num>{faDigits(m.points_available)}</Num>{m.points_pending ? <span className="text-xs text-hint"> (+{faDigits(m.points_pending)} در انتظار)</span> : null}</td>
              <td className="p-3"><Num>{money(m.wallet_balance)}</Num></td><td className="p-3"><Num>{money(m.spend)}</Num></td>
              <td className="p-3 text-hint">{m.last_purchase_at ? jDate(m.last_purchase_at) : "—"}</td></tr>)}</tbody></table></div>}
        </Panel>
        {pages > 1 && <div className="flex items-center justify-center gap-3 text-sm">
          <Button size="sm" variant="outline" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>قبلی</Button>
          <span className="text-hint">صفحه {faDigits(page)} از {faDigits(pages)}</span>
          <Button size="sm" variant="outline" disabled={page >= pages} onClick={() => setPage((p) => p + 1)}>بعدی</Button>
        </div>}
      </section>
    </div>
  );
}
