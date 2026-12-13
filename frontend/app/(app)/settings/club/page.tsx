"use client";
// Settings → Club: program, tiers, earn rules, campaigns, terms.
import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ApiError } from "@/lib/api";
import { faDigits, money } from "@/lib/fa";
import { Badge, Button, Input, Label } from "@/components/ui";

const TABS = [["program", "برنامه"], ["tiers", "سطح‌ها"], ["rules", "قوانین امتیاز"], ["campaigns", "کمپین‌ها"], ["terms", "قوانین باشگاه"]] as const;
const TRIGGERS: Record<string, string> = { purchase: "خرید", join: "عضویت", profile_complete: "تکمیل پروفایل", birthday: "تولد", first_purchase: "اولین خرید", review: "ثبت نظر", referral: "معرفی دوست" };

export default function ClubSettings() {
  const [tab, setTab] = useState<string>("program");
  const [msg, setMsg] = useState<{ tone: "ok" | "err"; text: string } | null>(null);
  const qc = useQueryClient();
  const q = useQuery<any>({ queryKey: ["club-program"], queryFn: () => api("/club/program") });
  const reload = () => qc.invalidateQueries({ queryKey: ["club-program"] });
  const ok = (text: string) => { setMsg({ tone: "ok", text }); reload(); };
  const bad = (e: unknown) => setMsg({ tone: "err", text: e instanceof ApiError ? e.message : "خطا" });
  const p = q.data;
  return (
    <div className="max-w-5xl space-y-4">
      <h1 className="text-xl font-bold">تنظیمات باشگاه مشتریان</h1>
      <div role="tablist" className="flex flex-wrap gap-1 border-b">{TABS.map(([k, l]) => <button key={k} role="tab" aria-selected={tab === k} onClick={() => { setTab(k); setMsg(null); }}
        className={`px-3 py-2 text-sm ${tab === k ? "border-b-2 border-brand font-bold text-brand" : "text-stone-600"}`}>{l}</button>)}</div>
      {msg && <p role={msg.tone === "err" ? "alert" : "status"} className={msg.tone === "err" ? "text-sm text-red-600" : "text-sm text-green-700"}>{msg.text}</p>}
      {p && tab === "program" && <Program p={p} ok={ok} bad={bad} />}
      {p && tab === "tiers" && <Tiers p={p} ok={ok} bad={bad} />}
      {p && tab === "rules" && <Rules p={p} ok={ok} bad={bad} />}
      {tab === "campaigns" && <Campaigns ok={ok} bad={bad} />}
      {p && tab === "terms" && <Terms p={p} ok={ok} bad={bad} />}
    </div>
  );
}
type P = { ok: (t: string) => void; bad: (e: unknown) => void };

function Program({ p, ok, bad }: P & { p: any }) {
  const [f, setF] = useState<any>({ earn_rate: p.earn_rate, pending_days: p.pending_days, expiry_months: p.expiry_months, point_value_rials: p.point_value_rials,
    min_redeem_points: p.min_redeem_points, max_redeem_percent: p.max_redeem_percent, active: p.active, thank_you_percent: p.settings?.thank_you_percent ?? 5, referral_monthly_limit: p.settings?.referral_monthly_limit ?? 10, approval_threshold: p.settings?.approval_threshold ?? 5000 });
  const fields: [string, string][] = [["earn_rate", "هر چند ریال = ۱ امتیاز"], ["pending_days", "روز انتظار تا فعال‌شدن امتیاز"], ["expiry_months", "اعتبار امتیاز (ماه)"], ["point_value_rials", "ارزش هر امتیاز (ریال)"],
    ["min_redeem_points", "حداقل امتیاز برای مصرف"], ["max_redeem_percent", "سقف مصرف از مبلغ سفارش (٪)"], ["thank_you_percent", "درصد کد تشکر خرید حضوری"], ["referral_monthly_limit", "سقف معرفی ماهانه"], ["approval_threshold", "آستانه تأیید مدیر برای تعدیل امتیاز"]];
  async function save() {
    const { thank_you_percent, referral_monthly_limit, approval_threshold, ...rest } = f;
    const n = (v: any) => Number(v);
    try { await api("/club/program", { method: "PUT", json: { earn_rate: n(rest.earn_rate), pending_days: n(rest.pending_days), expiry_months: n(rest.expiry_months), point_value_rials: n(rest.point_value_rials),
      min_redeem_points: n(rest.min_redeem_points), max_redeem_percent: n(rest.max_redeem_percent), active: rest.active, settings: { thank_you_percent: n(thank_you_percent), referral_monthly_limit: n(referral_monthly_limit), approval_threshold: n(approval_threshold) } } }); ok("ذخیره شد"); } catch (e) { bad(e); }
  }
  return (<div className="grid max-w-xl gap-3">{fields.map(([k, l]) => <div key={k}><Label htmlFor={k}>{l}</Label><Input id={k} value={f[k]} onChange={(e) => setF({ ...f, [k]: e.target.value })} /></div>)}
    <label className="flex gap-2 text-sm"><input type="checkbox" checked={f.active} onChange={(e) => setF({ ...f, active: e.target.checked })} />برنامه فعال است</label>
    <Button onClick={save}>ذخیره</Button></div>);
}

function Tiers({ p, ok, bad }: P & { p: any }) {
  const [n, setN] = useState({ name: "", min_spend_rials: "", multiplier: "1.25" });
  async function add() { try { await api("/club/tiers", { method: "POST", json: { name: n.name, min_spend_rials: Number(n.min_spend_rials), multiplier: Number(n.multiplier) } }); setN({ name: "", min_spend_rials: "", multiplier: "1.25" }); ok("سطح افزوده شد"); } catch (e) { bad(e); } }
  return (<div className="space-y-3"><table className="w-full text-sm"><thead className="text-right text-xs text-stone-500"><tr><th>سطح</th><th>حداقل خرید ۱۲ ماه</th><th>ضریب امتیاز</th></tr></thead>
    <tbody>{p.tiers.map((t: any) => <tr key={t.id} className="border-t"><td className="py-1"><Badge tone="brand">{t.name}</Badge></td><td>{money(t.min_spend_rials, true)}</td><td>×{faDigits(t.multiplier)}</td></tr>)}</tbody></table>
    <div className="flex gap-2"><Input placeholder="نام سطح" value={n.name} onChange={(e) => setN({ ...n, name: e.target.value })} /><Input placeholder="حداقل خرید (ریال)" value={n.min_spend_rials} onChange={(e) => setN({ ...n, min_spend_rials: e.target.value })} />
      <Input placeholder="ضریب" className="w-20" value={n.multiplier} onChange={(e) => setN({ ...n, multiplier: e.target.value })} /><Button disabled={!n.name} onClick={add}>افزودن</Button></div>
    <p className="text-xs text-stone-500">ارتقا فوری است؛ کاهش سطح فقط پس از پایان قفل ۱۲ ماهه و هر بار یک پله.</p></div>);
}

function Rules({ p, ok, bad }: P & { p: any }) {
  const [n, setN] = useState({ name: "", trigger: "purchase", points_fixed: "", multiplier: "" });
  async function add() { try { await api("/club/rules", { method: "POST", json: { name: n.name, trigger: n.trigger, points_fixed: n.points_fixed ? Number(n.points_fixed) : null, multiplier: n.multiplier ? Number(n.multiplier) : null, active: true, priority: 10 } }); setN({ name: "", trigger: "purchase", points_fixed: "", multiplier: "" }); ok("قانون افزوده شد"); } catch (e) { bad(e); } }
  async function toggle(r: any) { try { await api(`/club/rules/${r.id}`, { method: "PUT", json: { ...r, active: !r.active } }); ok("به‌روز شد"); } catch (e) { bad(e); } }
  async function del(id: string) { try { await api(`/club/rules/${id}`, { method: "DELETE" }); ok("حذف شد"); } catch (e) { bad(e); } }
  return (<div className="space-y-3"><table className="w-full text-sm"><tbody>{p.rules.map((r: any) => <tr key={r.id} className="border-t"><td className="py-1">{r.name}</td><td>{TRIGGERS[r.trigger] ?? r.trigger}</td>
    <td>{r.points_fixed ? `${faDigits(r.points_fixed)} امتیاز` : ""}{r.multiplier ? ` ×${faDigits(r.multiplier)}` : ""}</td>
    <td><Button variant="ghost" onClick={() => toggle(r)}>{r.active ? "غیرفعال‌سازی" : "فعال‌سازی"}</Button><Button variant="ghost" onClick={() => del(r.id)}>حذف</Button></td></tr>)}</tbody></table>
    <div className="flex flex-wrap gap-2"><Input placeholder="نام" value={n.name} onChange={(e) => setN({ ...n, name: e.target.value })} />
      <select aria-label="رویداد" className="rounded border px-2 text-sm" value={n.trigger} onChange={(e) => setN({ ...n, trigger: e.target.value })}>{Object.entries(TRIGGERS).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select>
      <Input placeholder="امتیاز ثابت" className="w-28" value={n.points_fixed} onChange={(e) => setN({ ...n, points_fixed: e.target.value })} /><Input placeholder="ضریب" className="w-20" value={n.multiplier} onChange={(e) => setN({ ...n, multiplier: e.target.value })} />
      <Button disabled={!n.name} onClick={add}>افزودن</Button></div></div>);
}

function Campaigns({ ok, bad }: P) {
  const q = useQuery<any[]>({ queryKey: ["club-campaigns"], queryFn: () => api("/club/campaigns") });
  const qc = useQueryClient();
  const re = () => qc.invalidateQueries({ queryKey: ["club-campaigns"] });
  async function run(id: string) { try { const r = await api(`/club/campaigns/${id}/run`, { method: "POST" }); re(); ok(`اجرا شد: ${faDigits(r.sent ?? r.audience ?? 0)} نفر`); } catch (e) { bad(e); } }
  async function setStatus(c: any, status: string) { try { await api(`/club/campaigns/${c.id}`, { method: "PUT", json: { name: c.name, audience: c.audience, reward: c.reward, message: c.message, schedule: c.schedule, status } }); re(); } catch (e) { bad(e); } }
  return (<div className="space-y-2">{(q.data ?? []).map((c) => <div key={c.id} className="space-y-1 rounded-xl border p-3 text-sm">
    <div className="flex items-center gap-2"><b>{c.name}</b><Badge tone={c.status === "active" ? "green" : "stone"}>{c.status === "draft" ? "پیش‌نویس" : c.status === "active" ? "فعال" : c.status === "paused" ? "متوقف" : "انجام‌شده"}</Badge></div>
    <p className="text-xs text-stone-600">{c.message}</p><p className="text-xs text-stone-500">استفاده: {faDigits(c.stats?.redeemed ?? 0)} · درآمد: {money(c.stats?.revenue ?? 0, true)}</p>
    <div className="flex gap-2"><Button variant="ghost" onClick={() => run(c.id)}>اجرا همین حالا</Button>
      <Button variant="ghost" onClick={() => setStatus(c, c.status === "active" ? "paused" : "active")}>{c.status === "active" ? "توقف" : "فعال‌سازی"}</Button></div></div>)}</div>);
}

function Terms({ p, ok, bad }: P & { p: any }) {
  const [t, setT] = useState<string>(p.settings?.terms ?? "");
  async function save() { try { await api("/club/program", { method: "PUT", json: { settings: { terms: t } } }); ok("ذخیره شد"); } catch (e) { bad(e); } }
  return (<div className="max-w-xl space-y-2"><Label htmlFor="t">متن قوانین باشگاه (در پورتال عضو نمایش داده می‌شود)</Label>
    <textarea id="t" rows={10} className="w-full rounded border p-2 text-sm" value={t} onChange={(e) => setT(e.target.value)} /><Button onClick={save}>ذخیره</Button></div>);
}
