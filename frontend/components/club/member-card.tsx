"use client";
// Club card on the person page (SPEC 8.x): tier, balances, expiring points, coupons, ledger, adjust + enroll.
import { useState } from "react";
import Link from "next/link";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ApiError } from "@/lib/api";
import { faDigits, money } from "@/lib/fa";
import { jDate } from "@/lib/jalali";
import { Badge, Button, Card, Input } from "@/components/ui";

export default function MemberCard({ personId }: { personId: string }) {
  const qc = useQueryClient();
  const q = useQuery<any>({ queryKey: ["club-person", personId], queryFn: () => api(`/club/person/${personId}`) });
  const [adj, setAdj] = useState({ points: "", reason: "" });
  const [err, setErr] = useState("");
  const [open, setOpen] = useState(false);
  const refresh = () => qc.invalidateQueries({ queryKey: ["club-person", personId] });
  const m = q.data;
  async function enroll() { setErr(""); try { await api(`/club/person/${personId}/enroll`, { method: "POST" }); refresh(); } catch (e) { setErr(e instanceof ApiError ? e.message : "خطا"); } }
  async function adjust() {
    setErr("");
    try { await api(`/club/members/${m.id}/adjust`, { method: "POST", json: { points: Number(adj.points), reason: adj.reason } }); setAdj({ points: "", reason: "" }); refresh(); }
    catch (e) { setErr(e instanceof ApiError ? e.message : "خطا"); }
  }
  if (q.isLoading) return <Card className="text-sm">در حال بارگذاری…</Card>;
  if (!m) return (
    <Card className="space-y-2 text-sm"><h2 className="font-medium">باشگاه مشتریان</h2><p className="text-stone-500">عضو باشگاه نیست.</p>
      <Button variant="ghost" onClick={enroll}>عضویت در باشگاه</Button>{err && <p role="alert" className="text-red-600">{err}</p>}</Card>);
  return (
    <Card className="space-y-2 text-sm">
      <div className="flex items-center gap-2"><h2 className="font-medium">باشگاه مشتریان</h2><Badge tone="brand">{m.tier.name}</Badge>{m.status !== "active" && <Badge tone="red">غیرفعال</Badge>}</div>
      <div className="text-xs text-stone-500">{m.member_no} · عضویت: {jDate(m.joined_at)}</div>
      <dl className="grid grid-cols-2 gap-x-2 gap-y-1">
        <dt className="text-stone-500">امتیاز قابل استفاده</dt><dd className="font-bold">{faDigits(m.points_available)}</dd>
        <dt className="text-stone-500">در انتظار</dt><dd>{faDigits(m.points_pending)}</dd>
        <dt className="text-stone-500">انقضا تا ۳۰ روز</dt><dd>{faDigits(m.points_expiring_30d)}</dd>
        <dt className="text-stone-500">کیف پول</dt><dd>{money(m.wallet_balance, true)}</dd>
        <dt className="text-stone-500">خرید ۱۲ ماه</dt><dd>{money(m.spend_12m, true)}</dd>
      </dl>
      {m.next_tier && <p className="text-xs text-stone-600">تا سطح «{m.next_tier.name}»: {money(m.next_tier.remaining_rials, true)}</p>}
      {m.coupons.length > 0 && <p className="text-xs">کدهای فعال: {m.coupons.map((c: any) => c.code).join("، ")}</p>}
      <div className="flex gap-2"><Button variant="ghost" onClick={() => setOpen(!open)}>{open ? "بستن ریز امتیازها" : "ریز امتیازها"}</Button><Link className="self-center text-xs text-brand" href={`/club-admin/members/${m.id}`}>صفحه عضو</Link></div>
      {open && <ul className="max-h-48 divide-y overflow-auto text-xs">{m.ledger.map((r: any, i: number) => <li key={i} className="flex justify-between py-1"><span>{r.label}{r.note ? ` — ${r.note}` : ""}</span><span dir="ltr">{r.points > 0 ? "+" : ""}{r.points}</span></li>)}</ul>}
      <div className="flex gap-1"><Input placeholder="±امتیاز" value={adj.points} onChange={(e) => setAdj({ ...adj, points: e.target.value })} className="w-20" />
        <Input placeholder="دلیل" value={adj.reason} onChange={(e) => setAdj({ ...adj, reason: e.target.value })} />
        <Button variant="ghost" disabled={!adj.points || !adj.reason} onClick={adjust}>ثبت</Button></div>
      {err && <p role="alert" className="text-red-600">{err}</p>}
    </Card>
  );
}
