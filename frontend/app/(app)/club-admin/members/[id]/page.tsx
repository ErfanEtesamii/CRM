"use client";
import { use, useState } from "react";
import Link from "next/link";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ApiError } from "@/lib/api";
import { faDigits, money } from "@/lib/fa";
import { jDate } from "@/lib/jalali";
import { Badge, Button, Card, Input, ListSkeleton } from "@/components/ui";

export default function MemberPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const qc = useQueryClient();
  const q = useQuery<any>({ queryKey: ["club-member", id], queryFn: () => api(`/club/members/${id}`) });
  const [f, setF] = useState({ points: "", reason: "" });
  const [msg, setMsg] = useState("");
  const m = q.data;
  async function adjust() { setMsg(""); try { await api(`/club/members/${id}/adjust`, { method: "POST", json: { points: Number(f.points), reason: f.reason } }); setF({ points: "", reason: "" }); qc.invalidateQueries({ queryKey: ["club-member", id] }); } catch (e) { setMsg(e instanceof ApiError ? e.message : "خطا"); } }
  if (!m) return <ListSkeleton rows={5} />;
  return (
    <div className="max-w-3xl space-y-3">
      <div className="flex items-center gap-2"><h1 className="text-xl font-bold">{m.name}</h1><Badge tone="brand">{m.tier.name}</Badge><span className="text-sm text-hint">{m.member_no}</span>
        <Link className="text-sm text-brand" href={`/people/${m.person_id}`}>پروفایل شخص</Link></div>
      <Card className="grid grid-cols-2 gap-2 text-sm md:grid-cols-4">
        <div>قابل استفاده<br /><b>{faDigits(m.points_available)}</b></div><div>در انتظار<br /><b>{faDigits(m.points_pending)}</b></div>
        <div>کیف پول<br /><b>{money(m.wallet_balance, true)}</b></div><div>کد معرفی<br /><b dir="ltr">{m.referral_code}</b></div></Card>
      <Card className="space-y-2 text-sm"><h2 className="font-medium">تعدیل دستی امتیاز</h2>
        <div className="flex gap-2"><Input placeholder="±امتیاز" className="w-24" value={f.points} onChange={(e) => setF({ ...f, points: e.target.value })} />
          <Input placeholder="دلیل (الزامی)" value={f.reason} onChange={(e) => setF({ ...f, reason: e.target.value })} /><Button disabled={!f.points || !f.reason} onClick={adjust}>ثبت</Button></div>
        {msg && <p role="alert" className="text-danger">{msg}</p>}</Card>
      <Card><h2 className="mb-1 text-sm font-medium">ریز امتیازها</h2><table className="w-full text-xs"><tbody>{m.ledger.map((r: any, i: number) => <tr key={i} className="border-t">
        <td className="py-1">{jDate(r.at)}</td><td>{r.label}</td><td>{r.note ?? ""}</td><td dir="ltr">{r.points > 0 ? "+" : ""}{r.points}</td><td>{r.status}</td><td>{r.expires_at ? `انقضا ${jDate(r.expires_at)}` : ""}</td></tr>)}</tbody></table></Card>
    </div>
  );
}
