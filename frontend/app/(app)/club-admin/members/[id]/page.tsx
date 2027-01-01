"use client";
import { use, useState, type ReactNode } from "react";
import Link from "next/link";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Building2, Cake, CalendarDays, ChevronDown, Mail, MapPin, Phone, ShoppingBag, Sparkles, StickyNote, UserRound, Users, type LucideIcon } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import { faDigits, money } from "@/lib/fa";
import { jDate } from "@/lib/jalali";
import { Badge, Button, Card, Empty, Input, ListSkeleton, Num, cn } from "@/components/ui";
import { SegTabs } from "@/components/ui/seg-tabs";

const STATUS = { won: ["موفق", "success"], lost: ["ناموفق", "danger"], open: ["در جریان", "info"] } as const;
const LEDGER_STATUS: Record<string, string> = { available: "قابل استفاده", pending: "در انتظار", consumed: "مصرف‌شده", expired: "منقضی", reversed: "برگشت‌خورده" };
const PAGE = 20;

function Info({ icon: I, label, children }: { icon: LucideIcon; label: string; children: ReactNode }) {
  if (!children) return null;
  return (
    <div className="flex items-start gap-3">
      <span className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-md bg-brand-soft text-brand"><I size={16} aria-hidden /></span>
      <div className="min-w-0"><div className="text-xs text-hint">{label}</div><div className="break-words text-sm font-medium">{children}</div></div>
    </div>
  );
}

function Stat({ label, children }: { label: string; children: ReactNode }) {
  return <div className="bg-card p-4"><div className="text-xs text-hint">{label}</div><div className="mt-1 text-base font-extrabold">{children}</div></div>;
}

/** The member's club card: who they are, and where they stand on the tier ladder. */
function ClubCard({ m, tiers }: { m: any; tiers: any[] }) {
  const at = tiers.findIndex((t) => t.id === m.tier.id);
  const next = at >= 0 ? tiers[at + 1] : undefined;
  const step = next ? Math.min(1, Math.max(0, (m.spend_12m - tiers[at].min_spend_rials) / (next.min_spend_rials - tiers[at].min_spend_rials))) : 0;
  return (
    <section className="rounded-2xl bg-rail p-6 text-rail-fg shadow-md md:p-8">
      <div className="grid gap-6 lg:grid-cols-2 lg:items-center">
        <div>
          <div className="flex flex-wrap items-center gap-3">
            <h1 className="text-[28px] font-extrabold leading-tight">{m.name}</h1>
            <span className="inline-flex items-center gap-1.5 rounded-full bg-accent px-3 py-1 text-xs font-extrabold text-on-accent"><Sparkles size={13} aria-hidden />{m.tier.name}</span>
          </div>
          <dl className="mt-5 flex flex-wrap gap-x-8 gap-y-2 text-sm">
            <div><dt className="opacity-70">شماره عضویت</dt><dd className="font-bold" dir="ltr">{m.member_no}</dd></div>
            <div><dt className="opacity-70">کد معرفی</dt><dd className="font-bold tracking-widest" dir="ltr">{m.referral_code}</dd></div>
            <div><dt className="opacity-70">عضویت از</dt><dd className="font-bold">{jDate(m.joined_at)}</dd></div>
          </dl>
          <Link className="mt-4 inline-block text-sm text-rail-fg underline underline-offset-4" href={`/people/${m.person_id}`}>پروفایل کامل شخص</Link>
        </div>
        {tiers.length > 0 && <div>
          <ol className="flex gap-1.5" aria-label="سطح‌های باشگاه">
            {tiers.map((t, i) => (
              <li key={t.id} className="flex-1" aria-current={i === at ? "step" : undefined}>
                <div className="relative h-2 overflow-hidden rounded-full bg-rail-on">
                  <div className="absolute inset-y-0 start-0 bg-[var(--hero-alert)]" style={{ width: i <= at ? "100%" : i === at + 1 ? `${step * 100}%` : 0 }} />
                </div>
                <div className={cn("mt-2 text-center text-xs", i === at ? "font-extrabold" : "opacity-60")}>{t.name}</div>
              </li>
            ))}
          </ol>
          <p className="mt-3 text-sm">{m.next_tier ? <>تا سطح {m.next_tier.name}: <b><Num>{money(m.next_tier.remaining_rials)}</Num></b> خرید دیگر</> : "بالاترین سطح باشگاه"}</p>
        </div>}
      </div>
    </section>
  );
}

function Order({ d }: { d: any }) {
  const [label, tone] = STATUS[d.status as keyof typeof STATUS] ?? [d.status, "neutral"];
  return (
    <details className="group rounded-lg border border-line open:bg-card2">
      <summary className="flex cursor-pointer list-none items-center gap-3 p-3 [&::-webkit-details-marker]:hidden">
        <span className="hidden h-10 w-10 shrink-0 items-center justify-center rounded-md bg-brand-soft text-brand sm:flex"><ShoppingBag size={18} aria-hidden /></span>
        <div className="min-w-0 flex-1">
          <div className="truncate text-sm font-bold">{d.title}</div>
          <div className="flex flex-wrap items-center gap-2 text-xs text-hint"><Num>{jDate(d.at)}</Num><Badge tone={tone} dot>{label}</Badge>
            {d.status === "won" && d.points != null && <Badge tone="warning">{faDigits(d.points)} امتیاز</Badge>}</div>
        </div>
        <Num className="text-sm font-extrabold">{money(d.amount)}</Num>
        <ChevronDown size={16} aria-hidden className="shrink-0 text-hint transition group-open:rotate-180" />
      </summary>
      <div className="space-y-2 border-t border-line p-3 text-sm">
        {d.lines.map((l: any, i: number) => <div key={i} className="flex justify-between gap-3"><span>{l.title} <span className="text-hint">× {faDigits(l.qty)}</span></span><Num>{money(l.unit_price)}</Num></div>)}
        {d.description && <p className="whitespace-pre-line break-words text-xs text-hint">{d.description}</p>}
        <div className="flex flex-wrap justify-between gap-2 text-xs text-hint"><span>کانال: {d.channel}، شماره {faDigits(d.number)}</span>
          <Link className="text-brand hover:underline" href={`/deals/${d.id}`}>باز کردن معامله</Link></div>
      </div>
    </details>
  );
}

export default function MemberPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const qc = useQueryClient();
  const q = useQuery<any>({ queryKey: ["club-member", id], queryFn: () => api(`/club/members/${id}`) });
  const full = useQuery<any>({ queryKey: ["club-member-full", id], queryFn: () => api(`/club/members/${id}/full`) });
  const program = useQuery<any>({ queryKey: ["club-program"], queryFn: () => api(`/club/program`) });
  const [f, setF] = useState({ points: "", reason: "" });
  const [msg, setMsg] = useState("");
  const [tab, setTab] = useState("orders");
  const [shown, setShown] = useState(PAGE);
  const m = q.data;
  async function adjust() { setMsg(""); try { await api(`/club/members/${id}/adjust`, { method: "POST", json: { points: Number(f.points), reason: f.reason } }); setF({ points: "", reason: "" }); qc.invalidateQueries({ queryKey: ["club-member", id] }); } catch (e) { setMsg(e instanceof ApiError ? e.message : "خطا"); } }
  if (!m) return <ListSkeleton rows={5} />;
  const p = full.data?.person;
  const deals: any[] = full.data?.deals ?? [];
  const acts: any[] = full.data?.activities ?? [];
  const won = deals.filter((d) => d.status === "won");
  return (
    <div className="club space-y-4 xl:space-y-6">
      <ClubCard m={m} tiers={program.data?.tiers ?? []} />

      <div className="grid grid-cols-2 gap-px overflow-hidden rounded-2xl border border-line bg-line shadow-sm md:grid-cols-3 xl:grid-cols-6">
        <Stat label="امتیاز قابل استفاده"><span className="text-accent">{faDigits(m.points_available)}</span>{m.points_pending > 0 && <span className="ms-2 text-xs font-medium text-hint">{faDigits(m.points_pending)} در انتظار</span>}</Stat>
        <Stat label="کیف پول"><Num>{money(m.wallet_balance)}</Num></Stat>
        <Stat label="خرید ۱۲ ماه اخیر"><Num>{money(m.spend_12m)}</Num></Stat>
        <Stat label="کل خرید موفق">{full.data ? <Num>{money(won.reduce((s, d) => s + (d.amount || 0), 0))}</Num> : "…"}</Stat>
        <Stat label="تعداد خرید">{full.data ? faDigits(won.length) : "…"}</Stat>
        <Stat label="آخرین خرید">{!full.data ? "…" : won[0] ? <Num>{jDate(won[0].at)}</Num> : "ندارد"}</Stat>
      </div>

      <div className="grid grid-cols-12 items-start gap-4 xl:gap-6">
        <div className="col-span-12 space-y-4 lg:col-span-8">
          <SegTabs value={tab} onChange={setTab} items={[{ key: "orders", label: `سفارش‌ها (${faDigits(deals.length)})`, icon: ShoppingBag }, { key: "points", label: "ریز امتیازها", icon: Sparkles }, { key: "acts", label: "فعالیت‌ها", icon: CalendarDays }]} />
          <Card>
            {full.isError && tab !== "points" && <p role="alert" className="text-sm text-danger">اطلاعات مشتری بارگیری نشد. صفحه را دوباره باز کنید.</p>}
            {full.isLoading && tab !== "points" && <ListSkeleton rows={4} />}

            {tab === "orders" && full.data && (deals.length === 0 ? <Empty title="سفارشی ثبت نشده است" /> :
              <div className="space-y-2">{deals.slice(0, shown).map((d) => <Order key={d.id} d={d} />)}
                {deals.length > shown && <Button variant="secondary" className="w-full" onClick={() => setShown(shown + PAGE)}>نمایش سفارش‌های بیشتر</Button>}</div>)}

            {tab === "points" && (m.ledger.length === 0 ? <Empty title="هنوز امتیازی ثبت نشده است" tip="امتیاز خریدها بعد از ثبت، اینجا دیده می‌شود." icon={<Sparkles size={22} />} /> :
              <ul className="divide-y divide-line">{m.ledger.map((r: any, i: number) => <li key={i} className="flex items-center gap-3 py-3">
                <span dir="ltr" className={cn("w-20 shrink-0 rounded-md py-1 text-center text-sm font-extrabold", r.points > 0 ? "bg-success-soft text-success" : "bg-danger-soft text-danger")}>{r.points > 0 ? "+" : ""}{faDigits(r.points)}</span>
                <div className="min-w-0 flex-1"><div className="truncate text-sm font-medium">{r.note ?? r.label}</div>
                  <div className="text-xs text-hint">{r.label}، <Num>{jDate(r.status === "pending" ? r.at : r.available_at ?? r.at)}</Num>{r.expires_at ? <>، انقضا <Num>{jDate(r.expires_at)}</Num></> : null}</div></div>
                <Badge>{LEDGER_STATUS[r.status] ?? r.status}</Badge></li>)}</ul>)}

            {tab === "acts" && full.data && (acts.length === 0 ? <Empty title="فعالیتی ثبت نشده است" /> :
              <ol className="ms-1.5 border-s border-line">{acts.map((a, i) => <li key={i} className="relative pb-4 ps-5 last:pb-0">
                <span aria-hidden className={cn("absolute -start-[5px] top-2 h-2.5 w-2.5 rounded-full", a.done ? "bg-success-solid" : "bg-warning")} />
                <div className="text-sm font-medium">{a.title}</div>
                <div className="text-xs text-hint"><Num>{jDate(a.at)}</Num>، {a.done ? "انجام شده" : "انجام نشده"}</div>
                {(a.result || a.description) && <p className="mt-1 whitespace-pre-line break-words text-xs">{a.result || a.description}</p>}</li>)}</ol>)}
          </Card>
        </div>

        <aside className="col-span-12 space-y-4 lg:col-span-4 xl:space-y-6">
          {p && <Card title="اطلاعات مشتری"><div className="space-y-3">
            <Info icon={Phone} label="تلفن">{p.phones?.length ? p.phones.map((x: any) => <a key={x.id} href={`tel:${x.number_norm}`} className="block hover:text-brand"><bdi dir="ltr">{x.number}</bdi></a>) : null}</Info>
            <Info icon={Mail} label="ایمیل">{p.emails?.join("، ")}</Info>
            <Info icon={Building2} label="شرکت">{p.companies?.map((c: any) => c.name).join("، ")}</Info>
            <Info icon={UserRound} label="سمت">{p.job_title}</Info>
            <Info icon={MapPin} label="نشانی">{p.addresses?.map((a: any) => [a.province, a.city, a.address_line, a.postal_code && `کد پستی ${a.postal_code}`].filter(Boolean).join("، ")).filter(Boolean).join(" / ")}</Info>
            <Info icon={Cake} label="تاریخ تولد">{p.birthday_jalali}</Info>
            <Info icon={UserRound} label="مسئول">{p.owner}</Info>
            <Info icon={Users} label="معرف">{p.referrer?.name}</Info>
            <Info icon={Users} label="گروه‌ها">{p.groups?.map((g: any) => g.name).join("، ")}</Info>
            <Info icon={Sparkles} label="شیوه آشنایی">{full.data.source}</Info>
            <Info icon={CalendarDays} label="تاریخ ثبت">{jDate(p.created_at)}</Info>
            {p.custom_defs?.map((d: any) => <Info key={d.id} icon={StickyNote} label={d.label}>{p.custom?.[d.id] ? String(p.custom[d.id]) : null}</Info>)}
            <Info icon={StickyNote} label="توضیحات">{p.notes_summary ? <span className="whitespace-pre-line">{p.notes_summary}</span> : null}</Info>
          </div></Card>}

          <Card title="تعدیل دستی امتیاز"><div className="space-y-2">
            <Input inputMode="numeric" aria-label="امتیاز" placeholder="امتیاز، مثلا ۵۰ یا -۵۰" value={f.points} onChange={(e) => setF({ ...f, points: e.target.value.replace(/[۰-۹]/g, (c) => String(c.charCodeAt(0) - 1776)) })} />
            <Input aria-label="دلیل" placeholder="دلیل (الزامی)" value={f.reason} onChange={(e) => setF({ ...f, reason: e.target.value })} />
            <Button className="w-full" disabled={!f.points || !f.reason} onClick={adjust}>ثبت امتیاز</Button>
            {msg && <p role="alert" className="text-sm text-danger">{msg}</p>}
          </div></Card>
        </aside>
      </div>
    </div>
  );
}
