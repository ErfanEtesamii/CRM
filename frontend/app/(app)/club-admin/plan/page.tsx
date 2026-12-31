"use client";
// The club plan in force: who is in each group, what puts a member on a tier, what they get and what is sent.
// Everything is read from the live programme, so an edit in the club settings shows up here.
import { useState } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, Building2, Coins, Filter, Gift, Globe, Megaphone, MessageSquareText, Printer, Store, Zap, type LucideIcon } from "lucide-react";
import { api } from "@/lib/api";
import { faDigits, money } from "@/lib/fa";
import { Badge, Button, Card, CardSkeleton, Empty, ErrorState, Num, cn } from "@/components/ui";
import { PageHeader } from "@/components/ui/page-header";
import { Block, count, pressable, tierColor, tint } from "@/components/club/dashboard/shared";

const SEGMENTS: { key: string; label: string; icon: LucideIcon; rule: string }[] = [
  { key: "b2b", label: "سازمانی", icon: Building2, rule: "دست‌کم یک خرید موفق سازمانی" },
  { key: "online", label: "اینترنتی", icon: Globe, rule: "خرید سازمانی ندارد و آخرین خریدش از سایت یا فروشگاه‌های اینترنتی است" },
  { key: "in_person", label: "حضوری", icon: Store, rule: "خرید سازمانی ندارد و آخرین خریدش حضوری است" },
];
const STATUS: Record<string, [string, "success" | "warning" | "neutral"]> = { active: ["فعال", "success"], paused: ["متوقف", "warning"], draft: ["پیش‌نویس، ارسال نمی‌شود", "neutral"] };

/** the settings the automation reads, said as sentences */
function actions(seg: string, s: any): string[] {
  const out: string[] = [];
  if (seg === "online") {
    if (s.online_next_percent) out.push(`بعد از خرید از سایت، کد ${faDigits(s.online_next_percent)}٪ برای خرید بعدی با ${faDigits(s.online_next_days ?? 7)} روز اعتبار`);
    if (s.second_purchase_multiplier > 1) out.push(`امتیاز خرید دوم ${faDigits(s.second_purchase_multiplier)} برابر`);
  }
  if (seg === "in_person") {
    if (s.thank_you_percent) out.push(`بعد از ثبت فروش حضوری، کد ${faDigits(s.thank_you_percent)}٪ با ${faDigits(s.thank_you_days ?? 10)} روز اعتبار`);
    for (const m of s.milestones ?? []) out.push(`خرید ${faDigits(m.orders)}ام حضوری: ${m.reward}`);
  }
  if (seg === "b2b" && s.b2b_follow_up_days != null) out.push(`${faDigits(s.b2b_follow_up_days)} روز بعد از خرید، کار «تماس رضایت سازمانی» برای مسئول معامله`);
  return out;
}

function Text({ label, children }: { label: string; children: string }) {
  return <div className="rounded-lg border border-line bg-card2 p-3"><div className="mb-1 text-xs text-hint">{label}</div><p className="whitespace-pre-line text-sm leading-7">{children}</p></div>;
}

export default function ClubPlan() {
  const [seg, setSeg] = useState("b2b");
  const program = useQuery<any>({ queryKey: ["club-program"], queryFn: () => api("/club/program") });
  const members = useQuery<any>({ queryKey: ["club-members", "plan"], queryFn: () => api("/club/members") });
  const campaigns = useQuery<any[]>({ queryKey: ["club-campaigns"], queryFn: () => api("/club/campaigns") });

  if (program.isError || members.isError) return <Card><ErrorState onRetry={() => { program.refetch(); members.refetch(); }} /></Card>;
  const p = program.data;
  if (!p || !members.data) return <CardSkeleton n={6} />;

  const s = p.settings ?? {};
  const current = SEGMENTS.find((x) => x.key === seg)!;
  const segCount = (k: string) => members.data.segments.find((x: any) => x.key === k)?.count ?? 0;
  const own = p.tiers.filter((t: any) => seg === "b2b" && t.segment === "b2b");
  const tiers: any[] = (own.length ? own : p.tiers.filter((t: any) => !t.segment)).slice().sort((a: any, b: any) => a.order - b.order);
  const shared = seg !== "b2b" || !own.length;           // online and in-person climb the same ladder
  const tierCount = (id: string) => members.data.tiers.find((x: any) => x.id === id)?.count ?? 0;
  const offers: string[] = s.offers?.[seg] ?? [];
  const auto = actions(seg, s);
  const camps = (campaigns.data ?? []).filter((c) => c.audience?.segments?.includes(seg));
  const welcome: string | undefined = s.welcome_messages?.[seg];

  return (
    <div className="space-y-4">
      <PageHeader className="mb-0" title="طرح باشگاه" description="قواعدی که همین حالا روی باشگاه اعمال می‌شود. تغییرشان از «تنظیمات باشگاه» است."
        actions={<Button variant="outline" onClick={() => window.print()}><Printer size={16} aria-hidden /> چاپ</Button>} />

      <Block icon={Coins} title="قواعد امتیاز (همه‌ی گروه‌ها)">
        <dl className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          {[["هر امتیاز با", money(p.earn_rate)], ["ارزش هر امتیاز", money(p.point_value_rials)], ["کمترین امتیاز قابل مصرف", `${count(p.min_redeem_points)} امتیاز`], ["اعتبار امتیاز", `${faDigits(p.expiry_months)} ماه`]].map(([l, v]) => (
            <div key={l} className="rounded-lg border border-line bg-card2 p-3"><dt className="text-xs text-hint">{l}</dt><dd className="mt-1 text-base font-bold"><Num>{v}</Num></dd></div>))}
        </dl>
      </Block>

      <div className="grid gap-3 sm:grid-cols-3" role="group" aria-label="گروه مشتری">
        {SEGMENTS.map((x) => { const on = x.key === seg; return (
          <button key={x.key} type="button" aria-pressed={on} onClick={() => setSeg(x.key)} className={cn("flex items-center gap-3 rounded-xl border p-4 text-start", pressable, on ? "border-accent bg-brand-soft" : "border-line bg-card")}>
            <span className={cn("flex h-11 w-11 shrink-0 items-center justify-center rounded-lg", on ? "bg-accent text-on-accent" : "bg-ov8 text-hint")}><x.icon size={20} aria-hidden /></span>
            <span><span className="block text-sm font-bold">مشتریان {x.label}</span><span className="text-xs text-hint">{count(segCount(x.key))} عضو</span></span>
          </button>); })}
      </div>

      <Block icon={Filter} title={`فیلتر گروه و سطح‌های ${current.label}`}
        aside={<Link href={`/club-admin?segment=${seg}`} className="inline-flex items-center gap-1 text-xs font-bold text-brand hover:underline">اعضای گروه<ArrowLeft size={14} aria-hidden /></Link>}>
        <p className="mb-3 rounded-lg bg-brand-soft px-3 py-2 text-sm"><b>عضو این گروه: </b>{current.rule}</p>
        <ol className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
          {tiers.map((t, i) => { const c = tierColor(t, i); return (
            <li key={t.id}>
              <Link href={`/club-admin?segment=${seg}&tier=${t.id}`} className={cn("group flex h-full flex-col rounded-xl border border-line bg-card2 p-4", pressable)} style={{ borderTop: `3px solid ${c}` }}>
                <span className="flex items-center justify-between gap-2"><b className="text-sm">{t.name}</b><span className="rounded-full px-2.5 text-xs font-bold" style={{ background: tint(c, 18) }}>{count(tierCount(t.id))}{shared ? " عضو (هر دو گروه)" : " عضو"}</span></span>
                <span className="mt-3 text-xs text-hint">معیار ورود (۱۲ ماه اخیر)</span>
                <span className="text-sm">{t.min_spend_rials > 0 ? <>خرید دست‌کم <Num className="font-bold">{money(t.min_spend_rials)}</Num></> : i === 0 ? "سطح شروع" : "بدون حداقل مبلغ"}</span>
                {t.min_orders > 0 && i > 0 && <span className="text-sm">و دست‌کم <b>{faDigits(t.min_orders)}</b> سفارش</span>}
                {t.multiplier > 1 && <span className="text-sm">ضریب امتیاز <b>{faDigits(t.multiplier)}</b></span>}
                <span className="mt-auto flex items-center gap-1 pt-3 text-xs text-brand">دیدن اعضا<ArrowLeft size={13} aria-hidden className="transition group-hover:-translate-x-1" /></span>
              </Link>
            </li>); })}
        </ol>
      </Block>

      <div className="grid items-start gap-4 xl:grid-cols-2">
        <Block icon={Gift} title="آفرها و مزایا">
          {offers.length === 0 ? <Empty title="آفری برای این گروه ثبت نشده است" /> :
            <ul className="flex flex-wrap gap-2">{offers.map((o) => <li key={o} className="rounded-full border border-line bg-card2 px-3 py-1 text-[13px]">{o}</li>)}</ul>}
        </Block>
        <Block icon={Zap} title="کارهای خودکار">
          {auto.length === 0 ? <Empty title="کار خودکاری تعریف نشده است" /> :
            <ul className="space-y-2">{auto.map((a) => <li key={a} className="rounded-lg border border-line bg-card2 px-3 py-2 text-sm">{a}</li>)}</ul>}
        </Block>
        <Block icon={MessageSquareText} title="متن‌ها">
          <div className="space-y-2">
            {welcome ? <Text label="پیام خوش‌آمدگویی">{welcome.replace("{{first_name}}", "[نام مشتری]").replace("{{member_no}}", "[شماره عضویت]")}</Text> : <Empty title="متن خوش‌آمدگویی ثبت نشده است" />}
            {seg === "b2b" && s.b2b_call_script && <Text label="متن تماس رضایت">{s.b2b_call_script}</Text>}
          </div>
        </Block>
        <Block icon={Megaphone} title="کمپین‌ها" aside={<Link href="/settings/club" className="text-xs font-bold text-brand hover:underline">تنظیمات</Link>}>
          {camps.length === 0 ? <Empty title="کمپینی برای این گروه نیست" /> :
            <ul className="space-y-2">{camps.map((c) => { const [label, tone] = STATUS[c.status] ?? [c.status, "neutral"]; return (
              <li key={c.id} className="flex items-center justify-between gap-3 rounded-lg border border-line bg-card2 px-3 py-2 text-sm"><span>{c.name}</span><Badge tone={tone} dot>{label}</Badge></li>); })}</ul>}
        </Block>
      </div>
    </div>
  );
}
