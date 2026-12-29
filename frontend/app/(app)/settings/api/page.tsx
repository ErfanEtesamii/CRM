"use client";
// API & webhooks (SPEC 12.7): scoped tokens (shown once), sandbox token, webhook subscriptions with delivery log and replay.
import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { faDigits } from "@/lib/fa";
import { jDateTime } from "@/lib/jalali";
import { KeyRound, Webhook } from "lucide-react";
import { Badge, Button, Card, Input } from "@/components/ui";
import { ToggleChip } from "@/components/ui/toggle-chip";
import { PageHeader } from "@/components/ui/page-header";

export default function ApiSettings() {
  const qc = useQueryClient();
  const cat = useQuery<any>({ queryKey: ["api-cat"], queryFn: () => api("/integrations/catalog") });
  const toks = useQuery<any[]>({ queryKey: ["api-tokens"], queryFn: () => api("/integrations/tokens") });
  const hooks = useQuery<any[]>({ queryKey: ["api-hooks"], queryFn: () => api("/integrations/webhooks") });
  const [t, setT] = useState({ name: "", scopes: [] as string[] }); const [shown, setShown] = useState<{ what: string; secret: string } | null>(null);
  const [h, setH] = useState({ name: "", url: "", events: [] as string[] }); const [err, setErr] = useState<string | null>(null); const [log, setLog] = useState<{ id: string; rows: any[] } | null>(null);
  const guard = async (fn: () => Promise<void>) => { setErr(null); try { await fn(); } catch (e: any) { setErr(e.message); } };
  const tog = (arr: string[], v: string) => arr.includes(v) ? arr.filter((x) => x !== v) : [...arr, v];
  const resources: string[] = cat.data?.resources ?? [];
  return (
    <div className="space-y-6"><PageHeader title="API و وبهوک" description="توکن‌های دسترسی برای اتصال ابزارهای بیرونی (مثل n8n) و اعلان رویدادها به سامانه‌های دیگر." />
      {shown && <Card className="space-y-1 border-warning bg-warning-soft text-sm"><b>{shown.what} — فقط همین یک بار نمایش داده می‌شود؛ همین حالا کپی کنید.</b><div dir="ltr" className="select-all break-all font-mono">{shown.secret}</div><button className="text-brand" onClick={() => setShown(null)}>کپی کردم</button></Card>}
      {err && <p role="alert" className="rounded-xl bg-danger-soft px-4 py-3 text-sm text-danger">{err}</p>}
      <section className="space-y-3"><h2 className="flex items-center gap-2 text-base font-extrabold"><span className="flex h-8 w-8 items-center justify-center rounded-xl bg-brand-soft text-brand"><KeyRound size={16} aria-hidden /></span>توکن‌ها</h2>
        <Card className="space-y-2 text-sm" title="توکن تازه" tip="دسترسی برای ابزارهای بیرونی" summary=""><Input placeholder="نام توکن (مثلاً n8n)" value={t.name} onChange={(e) => setT({ ...t, name: e.target.value })} />
          <div className="grid gap-2 md:grid-cols-2">{resources.map((r) => <span key={r} className="flex items-center gap-2 rounded-xl bg-ov px-3 py-2"><b className="min-w-24 flex-1 font-mono text-xs" dir="ltr">{r}</b>
            {["read", "write"].map((m) => <ToggleChip key={m} checked={t.scopes.includes(`${r}:${m}`)} onChange={() => setT({ ...t, scopes: tog(t.scopes, `${r}:${m}`) })}>{m === "read" ? "خواندن" : "نوشتن"}</ToggleChip>)}</span>)}</div>
          <div className="flex gap-2"><Button disabled={!t.name.trim() || !t.scopes.length} onClick={() => guard(async () => { const r = await api("/integrations/tokens", { method: "POST", json: t }); setShown({ what: "توکن", secret: r.token }); setT({ name: "", scopes: [] }); qc.invalidateQueries({ queryKey: ["api-tokens"] }); })}>ساخت توکن</Button>
            <Button variant="outline" onClick={() => guard(async () => { const r = await api("/integrations/sandbox/token", { method: "POST" }); setShown({ what: "توکن سندباکس (داده‌ی آزمایشی)", secret: r.token }); qc.invalidateQueries({ queryKey: ["api-tokens"] }); })}>توکن سندباکس</Button></div></Card>
        {(toks.data ?? []).map((k) => <Card key={k.id} className="flex flex-wrap items-center gap-3 text-sm transition hover:shadow-md"><b>{k.name}</b><span dir="ltr" className="font-mono text-xs">{k.prefix}…</span>{k.sandbox && <Badge tone="amber">سندباکس</Badge>}{!k.active && <Badge tone="red">باطل</Badge>}
          <span className="text-xs text-hint">{k.scopes.join(" ، ")} · آخرین استفاده: {k.last_used_at ? jDateTime(k.last_used_at) : "—"}</span>
          {k.active && <button className="text-danger" onClick={() => guard(async () => { if (confirm("این توکن باطل شود؟ برنامه‌هایی که از آن استفاده می‌کنند از کار می‌افتند.")) { await api(`/integrations/tokens/${k.id}/revoke`, { method: "POST" }); qc.invalidateQueries({ queryKey: ["api-tokens"] }); } })}>ابطال</button>}</Card>)}</section>
      <section className="space-y-3"><h2 className="flex items-center gap-2 text-base font-extrabold"><span className="flex h-8 w-8 items-center justify-center rounded-xl bg-brand-soft text-brand"><Webhook size={16} aria-hidden /></span>وبهوک‌ها</h2>
        <Card className="space-y-2 text-sm" title="وبهوک تازه" tip="اعلان رویدادها به سامانه‌های دیگر" summary=""><div className="flex gap-2"><Input placeholder="نام" value={h.name} onChange={(e) => setH({ ...h, name: e.target.value })} /><Input dir="ltr" placeholder="https://…" value={h.url} onChange={(e) => setH({ ...h, url: e.target.value })} /></div>
          <div className="flex flex-wrap gap-2">{(cat.data?.events ?? []).map((ev: string) => <ToggleChip key={ev} dir="ltr" checked={h.events.includes(ev)} onChange={() => setH({ ...h, events: tog(h.events, ev) })}>{ev}</ToggleChip>)}</div>
          <Button disabled={!h.name.trim() || !h.url || !h.events.length} onClick={() => guard(async () => { const r = await api("/integrations/webhooks", { method: "POST", json: h }); setShown({ what: "کلید امضای وبهوک", secret: r.secret }); setH({ name: "", url: "", events: [] }); qc.invalidateQueries({ queryKey: ["api-hooks"] }); })}>افزودن وبهوک</Button></Card>
        {(hooks.data ?? []).map((w) => <Card key={w.id} className="space-y-1 text-sm"><div className="flex flex-wrap items-center gap-2"><b>{w.name}</b><span dir="ltr" className="text-xs">{w.url}</span>{!w.active && <Badge tone="red">غیرفعال</Badge>}
          {w.consecutive_failures > 0 && <span className="text-xs text-danger">{faDigits(w.consecutive_failures)} شکست پیاپی</span>}
          <button className="text-brand" onClick={() => guard(async () => { await api(`/integrations/webhooks/${w.id}/test`, { method: "POST" }); setLog({ id: w.id, rows: await api(`/integrations/webhooks/${w.id}/deliveries`) }); })}>ارسال آزمایشی</button>
          <button className="text-brand" onClick={async () => setLog({ id: w.id, rows: await api(`/integrations/webhooks/${w.id}/deliveries`) })}>گزارش ارسال</button>
          <button className="text-brand" onClick={() => guard(async () => { await api(`/integrations/webhooks/${w.id}`, { method: "PATCH", json: { active: !w.active } }); qc.invalidateQueries({ queryKey: ["api-hooks"] }); })}>{w.active ? "غیرفعال" : "فعال‌سازی"}</button></div>
          {w.disabled_reason && <p className="text-xs text-danger">{w.disabled_reason}</p>}
          {log && log.id === w.id && <table className="w-full text-xs"><tbody>{log.rows.map((d: any) => <tr key={d.id} className="border-t"><td dir="ltr">{d.type}</td><td>{d.status}</td><td>{d.http_status ?? d.error ?? ""}</td><td>{jDateTime(d.created_at)}</td>
            <td><button className="text-brand" onClick={() => guard(async () => { await api(`/integrations/deliveries/${d.id}/replay`, { method: "POST" }); })}>ارسال مجدد</button></td></tr>)}</tbody></table>}</Card>)}</section>
    </div>);
}
