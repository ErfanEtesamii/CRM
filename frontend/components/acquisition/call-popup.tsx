"use client";
// Caller-ID popup: polls the live calls every few seconds; a ringing call shows the caller's file (open deals, last
// contact, owner) with one-tap «ثبت تماس». Dismissed calls are remembered for this browser tab only.
import { useEffect, useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Crown, PhoneIncoming, UserPlus, X } from "lucide-react";
import { api } from "@/lib/api";
import { faDigits, money } from "@/lib/fa";
import { ago } from "@/lib/jalali";
import { Avatar, Badge, Button, Num, Textarea, useToast } from "@/components/ui";

const KEY = "faraz.calls.dismissed";
const readD = (): string[] => { try { return JSON.parse(sessionStorage.getItem(KEY) || "[]"); } catch { return []; } };

export default function CallPopup() {
  const qc = useQueryClient(); const toast = useToast();
  const [dismissed, setDismissed] = useState<string[]>([]);
  const [note, setNote] = useState("");
  const [name, setName] = useState("");
  useEffect(() => setDismissed(readD()), []);
  const live = useQuery<any[]>({ queryKey: ["calls-live"], queryFn: () => api("/acquisition/calls/live"), refetchInterval: 4000, refetchIntervalInBackground: false, retry: false });
  const call = (live.data ?? []).find((c) => !dismissed.includes(c.id) && !c.logged);
  const close = (id: string) => { const d = [...dismissed, id].slice(-50); setDismissed(d); try { sessionStorage.setItem(KEY, JSON.stringify(d)); } catch { /* ignore */ } setNote(""); setName(""); };
  const log = useMutation({
    mutationFn: () => api(`/acquisition/calls/${call!.id}/log`, { method: "POST", json: { result: note || null, name: name || null } }),
    onSuccess: (r: any) => { toast.success("تماس ثبت شد"); close(call!.id); qc.invalidateQueries({ queryKey: ["calls"] }); if (r.person_id) qc.invalidateQueries({ queryKey: ["person", r.person_id] }); },
    onError: (e: any) => toast.error(e.message),
  });
  if (!call) return null;
  const p = call.person;
  return (
    <div role="dialog" aria-live="assertive" aria-label="تماس ورودی" className="fixed bottom-20 left-4 z-50 w-[min(360px,calc(100vw-2rem))] animate-pop overflow-hidden rounded-2xl border border-line bg-card shadow-pop lg:bottom-5">
      <div className="flex items-center gap-2 bg-brand px-3 py-2 text-brand-on">
        <span className="relative flex h-8 w-8 items-center justify-center rounded-full bg-accent text-on-accent"><span className="absolute inset-0 animate-ping rounded-full bg-accent opacity-40" aria-hidden /><PhoneIncoming size={16} aria-hidden /></span>
        <div className="min-w-0 flex-1 leading-tight"><div className="text-xs opacity-80">تماس ورودی{call.extension ? <> روی داخلی <Num>{faDigits(call.extension)}</Num></> : null}</div><bdi dir="ltr" className="num font-extrabold">{faDigits(call.caller)}</bdi></div>
        <button aria-label="بستن" onClick={() => close(call.id)} className="flex h-8 w-8 items-center justify-center rounded-md hover:bg-rail-hover"><X size={16} /></button>
      </div>
      <div className="space-y-2.5 p-3">
        {p ? (
          <div className="flex items-center gap-2.5">
            <Avatar name={p.name} id={p.id} size={40} />
            <div className="min-w-0 flex-1 leading-tight">
              <Link href={`/people/${p.id}`} className="flex items-center gap-1 font-extrabold hover:text-brand">{p.name}{p.vip && <Crown size={14} className="text-warning" aria-label="VIP" />}</Link>
              <div className="text-[11px] text-hint">کد <Num>{faDigits(p.code)}</Num>{p.owner && <> <span className="mx-1">|</span> مسئول: {p.owner}</>}</div>
            </div>
          </div>
        ) : call.company ? (
          <Link href={`/companies/${call.company.id}`} className="font-extrabold hover:text-brand">{call.company.name}</Link>
        ) : (
          <div className="space-y-1.5"><Badge tone="warning">شماره‌ی ناشناس</Badge>
            <input aria-label="نام تماس‌گیرنده" placeholder="نام (برای ساخت مخاطب جدید)" value={name} onChange={(e) => setName(e.target.value)} className="w-full rounded-lg bg-field px-2.5 py-1.5 text-sm" /></div>
        )}
        {call.deals?.length > 0 && <ul className="space-y-1">{call.deals.map((d: any, i: number) => (
          <li key={d.id} className={i > 0 ? "max-sm:hidden" : undefined}><Link href={`/${d.kind === "deal" ? "deals" : "cases"}/${d.id}`} className="flex items-center gap-2 rounded-lg bg-ov px-2 py-1 text-xs hover:bg-ov12">
            <Badge tone={d.kind === "deal" ? "brand" : "info"}>{d.kind === "deal" ? "معامله" : "کارت"}</Badge><span className="min-w-0 flex-1 truncate">{d.title}</span>{d.amount > 0 && <Num className="text-hint">{money(d.amount)}</Num>}</Link></li>))}</ul>}
        {call.last_activity && <p className="text-[11px] text-hint">آخرین ارتباط: {call.last_activity.title} <span className="mx-1">|</span> {ago(call.last_activity.at)}</p>}
        <Textarea aria-label="نتیجه تماس" rows={2} className="max-sm:h-10 max-sm:min-h-0" placeholder="نتیجه‌ی تماس…" value={note} onChange={(e) => setNote(e.target.value)} />
        <div className="flex gap-2">
          <Button className="flex-1" loading={log.isPending} onClick={() => log.mutate()}>{!p && name ? <><UserPlus size={15} aria-hidden /> ساخت و ثبت</> : "ثبت تماس"}</Button>
          {p && <Link href={`/people/${p.id}`}><Button variant="outline">پرونده</Button></Link>}
        </div>
      </div>
    </div>
  );
}
