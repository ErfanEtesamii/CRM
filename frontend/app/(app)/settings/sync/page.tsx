"use client";
// Settings → Order sync (SPEC 10.4): source cards, failed orders, product-mapping queue, source settings, Didar-compat keys.
import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ApiError } from "@/lib/api";
import { Badge, Button, Input, Label, Num, Select } from "@/components/ui";

const TABS = [["dash", "منابع"], ["failed", "سفارش‌های ناموفق"], ["map", "نگاشت محصول"], ["settings", "تنظیم منابع"], ["compat", "سازگاری با دیدار"]] as const;
const LIGHT: Record<string, "green" | "red" | "stone"> = { green: "green", red: "red", gray: "stone" };

export default function SyncSettings() {
  const [tab, setTab] = useState<string>("dash");
  const [msg, setMsg] = useState<{ tone: "ok" | "err"; text: string } | null>(null);
  const ok = (text: string) => setMsg({ tone: "ok", text });
  const bad = (e: unknown) => setMsg({ tone: "err", text: e instanceof ApiError ? e.message : "خطا" });
  return (
    <div className="space-y-4">
      <h1 className="text-xl font-bold">همگام‌سازی سفارش‌ها</h1>
      <div role="tablist" className="flex flex-wrap gap-1 border-b">
        {TABS.map(([k, l]) => <button key={k} role="tab" aria-selected={tab === k} onClick={() => { setTab(k); setMsg(null); }}
          className={`px-3 py-2 text-sm ${tab === k ? "border-b-2 border-brand font-bold text-brand" : "text-hint"}`}>{l}</button>)}
      </div>
      {msg && <p role={msg.tone === "err" ? "alert" : "status"} className={msg.tone === "err" ? "text-sm text-danger" : "text-sm text-success"}>{msg.text}</p>}
      {tab === "dash" && <Dash ok={ok} bad={bad} />}
      {tab === "failed" && <Failed ok={ok} bad={bad} />}
      {tab === "map" && <MapQueue ok={ok} bad={bad} />}
      {tab === "settings" && <Settings ok={ok} bad={bad} />}
      {tab === "compat" && <Compat ok={ok} bad={bad} />}
    </div>
  );
}
type P = { ok: (t: string) => void; bad: (e: unknown) => void };
const fmt = (d?: string) => (d ? new Date(d).toLocaleString("fa-IR") : "—");

function Dash({ ok, bad }: P) {
  const qc = useQueryClient();
  const q = useQuery<any[]>({ queryKey: ["sync-dash"], queryFn: () => api("/sync/dashboard"), refetchInterval: 20_000 });
  async function run(id: string) { try { const r = await api(`/sync/sources/${id}/run`, { method: "POST" }); qc.invalidateQueries({ queryKey: ["sync-dash"] }); ok(r.error ? "اجرا با خطا مواجه شد" : `${r.fetched} سفارش بررسی شد`); } catch (e) { bad(e); } }
  async function toggle(id: string) { try { await api(`/sync/sources/${id}/toggle`, { method: "POST" }); qc.invalidateQueries({ queryKey: ["sync-dash"] }); } catch (e) { bad(e); } }
  return (
    <div className="grid gap-3 md:grid-cols-2">
      {(q.data ?? []).map((s) => (
        <div key={s.id} className="space-y-2 rounded-xl border p-3">
          <div className="flex items-center gap-2"><span className="font-bold">{s.name}</span><Badge tone={LIGHT[s.light]}>{s.light === "green" ? "فعال" : s.light === "red" ? "دچار خطا" : "غیرفعال"}</Badge></div>
          <div className="text-xs text-hint">آخرین موفقیت: {fmt(s.last_success_at)}<span className="mx-1">|</span>امروز: <Num>{s.orders_today}</Num><span className="mx-1">|</span>ناموفق: <Num>{s.failed}</Num></div>
          {s.last_error && <p className="text-xs text-danger">{s.last_error} ({s.consecutive_failures} بار پیاپی)</p>}
          <div className="flex gap-2"><Button variant="ghost" onClick={() => run(s.id)}>اجرای همین حالا</Button><Button variant="ghost" onClick={() => toggle(s.id)}>{s.active ? "توقف" : "فعال‌سازی"}</Button></div>
        </div>))}
    </div>
  );
}

function Failed({ ok, bad }: P) {
  const qc = useQueryClient();
  const q = useQuery<any[]>({ queryKey: ["sync-failed"], queryFn: () => api("/sync/orders?status=failed") });
  const [raw, setRaw] = useState<any>(null);
  const inv = () => qc.invalidateQueries({ queryKey: ["sync-failed"] });
  async function act(id: string, what: string) { try { await api(`/sync/orders/${id}/${what}`, { method: "POST" }); inv(); ok("انجام شد"); } catch (e) { bad(e); } }
  async function show(id: string) { try { setRaw(await api(`/sync/orders/${id}`)); } catch (e) { bad(e); } }
  return (
    <div className="space-y-2">
      {(q.data ?? []).map((o) => (
        <div key={o.id} className="flex flex-wrap items-center gap-3 rounded-xl border p-3">
          <span dir="ltr" className="font-mono text-sm">{o.external_ref}</span><span className="flex-1 text-xs text-danger">{o.error}</span>
          <Button variant="ghost" onClick={() => act(o.id, "retry")}>تلاش دوباره</Button>
          <Button variant="ghost" onClick={() => act(o.id, "manual")}>ثبت دستی شد — دیگر تلاش نکن</Button>
          <Button variant="ghost" onClick={() => act(o.id, "ignored")}>نادیده</Button>
          <Button variant="ghost" onClick={() => show(o.id)}>JSON خام</Button>
        </div>))}
      {q.data?.length === 0 && <p className="text-sm text-hint">سفارش ناموفقی نیست.</p>}
      {raw && <pre dir="ltr" className="max-h-80 overflow-auto rounded bg-card p-2 text-xs">{JSON.stringify(raw.raw, null, 2)}</pre>}
    </div>
  );
}

function MapQueue({ ok, bad }: P) {
  const qc = useQueryClient();
  const q = useQuery<any[]>({ queryKey: ["sync-map"], queryFn: () => api("/sync/mapping") });
  const [term, setTerm] = useState<Record<string, string>>({});
  const [found, setFound] = useState<Record<string, any[]>>({});
  const k = (m: any) => `${m.source_id}|${m.external_key}`;
  async function search(m: any) { try { const r = await api(`/products?q=${encodeURIComponent(term[k(m)] ?? m.title)}`); setFound({ ...found, [k(m)]: r.items ?? r }); } catch (e) { bad(e); } }
  async function map(m: any, pid: string) { try { const r = await api("/sync/mapping", { method: "POST", json: { source_id: m.source_id, external_key: m.external_key, product_id: pid, title: m.title } }); qc.invalidateQueries({ queryKey: ["sync-map"] }); ok(`نگاشت ذخیره شد؛ ${r.retried_synced} سفارش همگام شد`); } catch (e) { bad(e); } }
  return (
    <div className="space-y-3">
      {(q.data ?? []).map((m) => (
        <div key={k(m)} className="space-y-2 rounded-xl border p-3">
          <div><b>{m.title}</b> <span className="text-xs text-hint">({m.source}<span className="mx-1">|</span><span dir="ltr">{m.external_key}</span><span className="mx-1">|</span><Num>{m.orders}</Num> سفارش)</span></div>
          <div className="flex gap-2"><Input aria-label="جستجوی محصول" placeholder="جستجوی محصول CRM" value={term[k(m)] ?? ""} onChange={(e) => setTerm({ ...term, [k(m)]: e.target.value })} /><Button onClick={() => search(m)}>جستجو</Button></div>
          <div className="flex flex-wrap gap-2">{(found[k(m)] ?? []).slice(0, 8).map((p: any) => <Button key={p.id} variant="ghost" onClick={() => map(m, p.id)}>{p.title}</Button>)}</div>
        </div>))}
      {q.data?.length === 0 && <p className="text-sm text-hint">محصول نگاشت‌نشده‌ای نیست.</p>}
    </div>
  );
}

function Settings({ ok, bad }: P) {
  const qc = useQueryClient();
  const q = useQuery<any[]>({ queryKey: ["sync-sources"], queryFn: () => api("/sync/sources") });
  const [edit, setEdit] = useState<any | null>(null);
  async function save() {
    try {
      await api(`/sync/sources/${edit.id}`, { method: "PUT", json: { config: edit.config, poll_interval_sec: Number(edit.poll_interval_sec), ship_from_city: edit.ship_from_city,
        commission_percent: edit.commission_percent === "" || edit.commission_percent == null ? null : Number(edit.commission_percent), warehouse: edit.warehouse } });
      setEdit(null); qc.invalidateQueries({ queryKey: ["sync-sources"] }); ok("ذخیره شد");
    } catch (e) { bad(e); }
  }
  if (edit) return (
    <div className="grid gap-3 rounded-xl border p-4 md:grid-cols-2">
      <h2 className="font-bold md:col-span-2">{edit.name}</h2>
      {["base_url", "token", "user_agent"].map((f) => (
        <div key={f}><Label>{f}</Label><Input dir="ltr" aria-label={f} value={edit.config?.[f] ?? ""} onChange={(e) => setEdit({ ...edit, config: { ...edit.config, [f]: e.target.value } })} /></div>))}
      <div><Label>فاصلهٔ بررسی (ثانیه)</Label><Input dir="ltr" aria-label="فاصله" value={edit.poll_interval_sec} onChange={(e) => setEdit({ ...edit, poll_interval_sec: e.target.value })} /></div>
      <div><Label>شهر ارسال</Label><Input aria-label="شهر ارسال" value={edit.ship_from_city ?? ""} onChange={(e) => setEdit({ ...edit, ship_from_city: e.target.value })} /></div>
      <div><Label>کمیسیون (٪)</Label><Input dir="ltr" aria-label="کمیسیون" value={edit.commission_percent ?? ""} onChange={(e) => setEdit({ ...edit, commission_percent: e.target.value })} /></div>
      <div className="flex gap-2 md:col-span-2"><Button onClick={save}>ذخیره</Button><Button variant="ghost" onClick={() => setEdit(null)}>انصراف</Button></div>
    </div>
  );
  return <div className="space-y-2">{(q.data ?? []).map((s) => (
    <div key={s.id} className="flex items-center gap-3 rounded-xl border p-3"><span className="flex-1 font-bold">{s.name}</span><Badge tone={s.active ? "green" : "stone"}>{s.active ? "فعال" : "غیرفعال"}</Badge>
      <Button variant="ghost" onClick={() => setEdit({ ...s })}>تنظیمات</Button></div>))}</div>;
}

function Compat({ ok, bad }: P) {
  const qc = useQueryClient();
  const tokens = useQuery<any[]>({ queryKey: ["compat-tokens"], queryFn: () => api("/sync/compat-tokens") });
  const log = useQuery<any[]>({ queryKey: ["compat-log"], queryFn: () => api("/sync/compat-log") });
  const [name, setName] = useState("");
  const [shown, setShown] = useState<string | null>(null);
  async function create() { try { const r = await api("/sync/compat-tokens", { method: "POST", json: { name } }); setShown(r.token); setName(""); qc.invalidateQueries({ queryKey: ["compat-tokens"] }); } catch (e) { bad(e); } }
  async function revoke(id: string) { try { await api(`/sync/compat-tokens/${id}`, { method: "DELETE" }); qc.invalidateQueries({ queryKey: ["compat-tokens"] }); ok("کلید باطل شد"); } catch (e) { bad(e); } }
  return (
    <div className="space-y-3">
      <p className="text-xs text-hint">سرویس Order Sync فعلی فقط نشانی پایه را به <span dir="ltr">/api/v1/didar-compat</span> و کلید را به کلید زیر تغییر می‌دهد.</p>
      <div className="flex gap-2"><Input aria-label="نام کلید" placeholder="نام کلید" value={name} onChange={(e) => setName(e.target.value)} /><Button onClick={create} disabled={!name.trim()}>ساخت کلید</Button></div>
      {shown && <p className="rounded bg-warning-soft p-2 text-sm">کلید (فقط همین یک بار): <b dir="ltr" className="font-mono">{shown}</b></p>}
      {(tokens.data ?? []).map((t) => <div key={t.id} className="flex items-center gap-3 rounded-xl border p-2 text-sm"><span className="flex-1">{t.name}</span><Badge tone={t.active ? "green" : "stone"}>{t.active ? "فعال" : "باطل"}</Badge><span className="text-xs">{fmt(t.last_used_at)}</span>{t.active && <Button variant="ghost" onClick={() => revoke(t.id)}>ابطال</Button>}</div>)}
      <h2 className="pt-2 font-bold">آخرین فراخوانی‌ها</h2>
      <ul className="space-y-1 text-xs">{(log.data ?? []).slice(0, 30).map((l, i) => <li key={i} dir="ltr">{fmt(l.at)} {l.path} → {l.status}</li>)}</ul>
    </div>
  );
}
