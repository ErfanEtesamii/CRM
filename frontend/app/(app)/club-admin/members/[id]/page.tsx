"use client";
import { use, useState } from "react";
import Link from "next/link";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ApiError } from "@/lib/api";
import { faDigits, money } from "@/lib/fa";
import { jDate } from "@/lib/jalali";
import { Badge, Button, Card, Input, ListSkeleton } from "@/components/ui";

const STATUS: Record<string, string> = { won: "موفق", lost: "ناموفق", open: "در جریان" };
const LEDGER_STATUS: Record<string, string> = { available: "قابل استفاده", pending: "در انتظار", consumed: "مصرف‌شده", expired: "منقضی", reversed: "برگشت‌خورده" };

function Info({ label, value }: { label: string; value: React.ReactNode }) {
  if (!value) return null;
  return <div><span className="text-hint">{label}: </span>{value}</div>;
}

export default function MemberPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const qc = useQueryClient();
  const q = useQuery<any>({ queryKey: ["club-member", id], queryFn: () => api(`/club/members/${id}`) });
  const full = useQuery<any>({ queryKey: ["club-member-full", id], queryFn: () => api(`/club/members/${id}/full`) });
  const [f, setF] = useState({ points: "", reason: "" });
  const [msg, setMsg] = useState("");
  const m = q.data;
  async function adjust() { setMsg(""); try { await api(`/club/members/${id}/adjust`, { method: "POST", json: { points: Number(f.points), reason: f.reason } }); setF({ points: "", reason: "" }); qc.invalidateQueries({ queryKey: ["club-member", id] }); } catch (e) { setMsg(e instanceof ApiError ? e.message : "خطا"); } }
  if (!m) return <ListSkeleton rows={5} />;
  const p = full.data?.person;
  const deals: any[] = full.data?.deals ?? [];
  const won = deals.filter((d) => d.status === "won");
  return (
    <div className="max-w-5xl space-y-3">
      <div className="flex flex-wrap items-center gap-2"><h1 className="text-xl font-bold">{m.name}</h1><Badge tone="brand">{m.tier.name}</Badge><span className="text-sm text-hint">{m.member_no}</span>
        <Link className="text-sm text-brand" href={`/people/${m.person_id}`}>پروفایل شخص</Link></div>
      <Card className="grid grid-cols-2 gap-2 text-sm md:grid-cols-4">
        <div>قابل استفاده<br /><b>{faDigits(m.points_available)}</b></div><div>در انتظار<br /><b>{faDigits(m.points_pending)}</b></div>
        <div>کیف پول<br /><b>{money(m.wallet_balance)}</b></div><div>کد معرفی<br /><b dir="ltr">{m.referral_code}</b></div>
        <div>خرید ۱۲ ماه اخیر<br /><b>{money(m.spend_12m)}</b></div>
        <div>کل خرید موفق<br /><b>{money(won.reduce((s, d) => s + (d.amount || 0), 0))}</b></div>
        <div>تعداد خرید<br /><b>{faDigits(won.length)}</b></div>
        <div>آخرین خرید<br /><b>{won[0] ? jDate(won[0].at) : "ندارد"}</b></div></Card>

      {full.isError && <Card><p role="alert" className="text-sm text-danger">اطلاعات مشتری بارگیری نشد.</p></Card>}
      {full.isLoading && <ListSkeleton rows={4} />}
      {p && <Card className="space-y-1 text-sm"><h2 className="font-medium">اطلاعات مشتری</h2>
        <div className="grid gap-1 md:grid-cols-2">
          <Info label="تلفن" value={p.phones?.length ? <span dir="ltr">{p.phones.map((x: any) => x.number).join(" , ")}</span> : null} />
          <Info label="ایمیل" value={p.emails?.join(" , ")} />
          <Info label="شرکت" value={p.companies?.map((c: any) => c.name).join("، ")} />
          <Info label="سمت" value={p.job_title} />
          <Info label="تاریخ تولد" value={p.birthday_jalali} />
          <Info label="مسئول" value={p.owner} />
          <Info label="شیوه آشنایی" value={full.data.source} />
          <Info label="معرف" value={p.referrer?.name} />
          <Info label="گروه‌ها" value={p.groups?.map((g: any) => g.name).join("، ")} />
          <Info label="تاریخ ثبت" value={jDate(p.created_at)} />
          {p.addresses?.map((a: any) => <Info key={a.id} label="نشانی" value={[a.province, a.city, a.address_line, a.postal_code && `کد پستی ${a.postal_code}`].filter(Boolean).join("، ")} />)}
          {p.custom_defs?.map((d: any) => <Info key={d.id} label={d.label} value={p.custom?.[d.id] ? String(p.custom[d.id]) : null} />)}
        </div>
        {p.notes_summary && <p className="whitespace-pre-line border-t pt-1">{p.notes_summary}</p>}</Card>}

      <Card className="space-y-2 text-sm"><h2 className="font-medium">تعدیل دستی امتیاز</h2>
        <div className="flex gap-2"><Input placeholder="±امتیاز" className="w-24" value={f.points} onChange={(e) => setF({ ...f, points: e.target.value })} />
          <Input placeholder="دلیل (الزامی)" value={f.reason} onChange={(e) => setF({ ...f, reason: e.target.value })} /><Button disabled={!f.points || !f.reason} onClick={adjust}>ثبت</Button></div>
        {msg && <p role="alert" className="text-danger">{msg}</p>}</Card>

      <Card><h2 className="mb-1 text-sm font-medium">ریز امتیازها</h2>
        {m.ledger.length === 0 ? <p className="text-xs text-hint">هنوز امتیازی ثبت نشده است.</p> :
          <div className="overflow-x-auto"><table className="w-full text-xs"><tbody>{m.ledger.map((r: any, i: number) => <tr key={i} className="border-t">
            <td className="py-1">{jDate(r.status === "pending" ? r.at : r.available_at ?? r.at)}</td><td>{r.label}</td><td>{r.note ?? ""}</td><td dir="ltr">{r.points > 0 ? "+" : ""}{faDigits(r.points)}</td><td>{LEDGER_STATUS[r.status] ?? r.status}</td><td>{r.expires_at ? `انقضا ${jDate(r.expires_at)}` : ""}</td></tr>)}</tbody></table></div>}</Card>

      {full.data && <Card className="space-y-1 text-sm"><h2 className="font-medium">سفارش‌ها ({faDigits(deals.length)})</h2>
        {deals.length === 0 && <p className="text-xs text-hint">سفارشی ثبت نشده است.</p>}
        {deals.map((d) => <details key={d.id} className="border-t py-1">
          <summary className="cursor-pointer">{jDate(d.at)} | {d.title} | {money(d.amount)} | {STATUS[d.status] ?? d.status}{d.status === "won" ? ` | امتیاز: ${d.points == null ? "ثبت نشده" : faDigits(d.points)}` : ""}</summary>
          <div className="space-y-1 p-2 text-xs">
            {d.lines.map((l: any, i: number) => <div key={i}>{l.title} | تعداد {faDigits(l.qty)} | {money(l.unit_price)}</div>)}
            <div className="text-hint">کانال: {d.channel} | شماره {faDigits(d.number)}</div>
            {d.description && <p className="whitespace-pre-line">{d.description}</p>}
            <Link className="text-brand" href={`/deals/${d.id}`}>باز کردن معامله</Link>
          </div></details>)}</Card>}

      {full.data?.activities.length > 0 && <Card className="space-y-1 text-sm"><h2 className="font-medium">آخرین فعالیت‌ها</h2>
        {full.data.activities.map((a: any, i: number) => <div key={i} className="border-t py-1 text-xs">
          <div>{jDate(a.at)} | {a.title} | {a.done ? "انجام شده" : "انجام نشده"}</div>
          {(a.result || a.description) && <p className="whitespace-pre-line text-hint">{a.result || a.description}</p>}</div>)}</Card>}
    </div>
  );
}
