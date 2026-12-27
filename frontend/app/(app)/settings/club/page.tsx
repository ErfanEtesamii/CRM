"use client";
// Settings → Club: program, tiers, earn rules, campaigns, terms.
import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ApiError } from "@/lib/api";
import { faDigits, money } from "@/lib/fa";
import { Badge, Button, Input, Label, Num, Switch } from "@/components/ui";
import { PageHeader } from "@/components/ui/page-header";
import { SegTabs } from "@/components/ui/seg-tabs";
import { Coins, Crown, History, Megaphone, ScrollText, Settings2, type LucideIcon } from "lucide-react";
import BackfillPanel from "@/components/club/backfill-panel";

const ICONS: Record<string, LucideIcon> = { program: Settings2, tiers: Crown, rules: Coins, campaigns: Megaphone, terms: ScrollText, backfill: History };
const TABS = [["program", "برنامه"], ["tiers", "سطح‌ها"], ["rules", "قوانین امتیاز"], ["campaigns", "کمپین‌ها"], ["terms", "قوانین باشگاه"], ["backfill", "امتیاز خریدهای قبلی"]] as const;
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
    <div className="space-y-4">
      <PageHeader title="تنظیمات باشگاه مشتریان" description="قواعد امتیاز، سطح‌ها، کمپین‌ها و متن قوانینی که اعضا در پورتال می‌بینند." />
      <SegTabs value={tab} onChange={(k) => { setTab(k); setMsg(null); }} items={TABS.map(([k, l]) => ({ key: k, label: l, icon: ICONS[k] }))} />
      {msg && <p role={msg.tone === "err" ? "alert" : "status"} className={`rounded-xl px-4 py-3 text-sm ${msg.tone === "err" ? "bg-danger-soft text-danger" : "bg-success-soft text-success"}`}>{msg.text}</p>}
      {p && tab === "program" && <Program p={p} ok={ok} bad={bad} />}
      {p && tab === "tiers" && <Tiers p={p} ok={ok} bad={bad} />}
      {p && tab === "rules" && <Rules p={p} ok={ok} bad={bad} />}
      {tab === "campaigns" && <Campaigns ok={ok} bad={bad} />}
      {p && tab === "terms" && <Terms p={p} ok={ok} bad={bad} />}
      {p && tab === "backfill" && <BackfillPanel program={p} ok={ok} bad={bad} />}
    </div>
  );
}
type P = { ok: (t: string) => void; bad: (e: unknown) => void };

function Program({ p, ok, bad }: P & { p: any }) {
  const [f, setF] = useState<any>({ earn_rate: p.earn_rate, pending_days: p.pending_days, expiry_months: p.expiry_months, point_value_rials: p.point_value_rials,
    min_redeem_points: p.min_redeem_points, max_redeem_percent: p.max_redeem_percent, active: p.active, thank_you_percent: p.settings?.thank_you_percent ?? 5, referral_monthly_limit: p.settings?.referral_monthly_limit ?? 10, approval_threshold: p.settings?.approval_threshold ?? 5000 });
  const groups: [string, string, [string, string][]][] = [
    ["امتیازدهی", "هر خرید چقدر امتیاز بدهد و کی فعال شود", [["earn_rate", "هر چند ریال = ۱ امتیاز"], ["pending_days", "روز انتظار تا فعال‌شدن امتیاز"], ["expiry_months", "اعتبار امتیاز (ماه)"], ["point_value_rials", "ارزش هر امتیاز (ریال)"]]],
    ["مصرف امتیاز", "شرایط استفاده‌ی اعضا از امتیازشان", [["min_redeem_points", "حداقل امتیاز برای مصرف"], ["max_redeem_percent", "سقف مصرف از مبلغ سفارش (٪)"]]],
    ["سایر", "تشکر، معرفی دوستان و تعدیل دستی", [["thank_you_percent", "درصد کد تشکر خرید حضوری"], ["referral_monthly_limit", "سقف معرفی ماهانه"], ["approval_threshold", "آستانه تأیید مدیر برای تعدیل امتیاز"]]],
  ];
  async function save() {
    const { thank_you_percent, referral_monthly_limit, approval_threshold, ...rest } = f;
    const n = (v: any) => Number(v);
    try { await api("/club/program", { method: "PUT", json: { earn_rate: n(rest.earn_rate), pending_days: n(rest.pending_days), expiry_months: n(rest.expiry_months), point_value_rials: n(rest.point_value_rials),
      min_redeem_points: n(rest.min_redeem_points), max_redeem_percent: n(rest.max_redeem_percent), active: rest.active, settings: { thank_you_percent: n(thank_you_percent), referral_monthly_limit: n(referral_monthly_limit), approval_threshold: n(approval_threshold) } } }); ok("ذخیره شد"); } catch (e) { bad(e); }
  }
  return (
    <div className="max-w-4xl space-y-4">
      <div className="flex items-center gap-4 rounded-2xl border border-line bg-card p-4 shadow-sm">
        <Switch label="برنامه فعال است" checked={f.active} onChange={(v) => setF({ ...f, active: v })} />
        <div><b className="block">{f.active ? "برنامه‌ی باشگاه فعال است" : "برنامه‌ی باشگاه غیرفعال است"}</b><span className="text-xs text-hint">با غیرفعال‌کردن، امتیاز جدید ثبت نمی‌شود.</span></div>
      </div>
      {groups.map(([title, hint, fields]) => (
        <div key={title} className="rounded-2xl border border-line bg-card p-5 shadow-sm">
          <div className="mb-4"><h3 className="flex items-center gap-2 text-base font-extrabold before:h-5 before:w-1 before:rounded-full before:bg-accent before:content-['']">{title}</h3><p className="mt-1 text-xs text-hint">{hint}</p></div>
          <div className="grid gap-4 md:grid-cols-2">{fields.map(([k, l]) => <div key={k}><Label htmlFor={k}>{l}</Label><Input id={k} dir="ltr" className="text-right font-bold" value={f[k]} onChange={(e) => setF({ ...f, [k]: e.target.value })} /></div>)}</div>
        </div>))}
      <Button size="lg" onClick={save}>ذخیره</Button>
    </div>
  );
}

function Tiers({ p, ok, bad }: P & { p: any }) {
  const [n, setN] = useState({ name: "", min_spend_rials: "", multiplier: "1.25" });
  async function add() { try { await api("/club/tiers", { method: "POST", json: { name: n.name, min_spend_rials: Number(n.min_spend_rials), multiplier: Number(n.multiplier) } }); setN({ name: "", min_spend_rials: "", multiplier: "1.25" }); ok("سطح افزوده شد"); } catch (e) { bad(e); } }
  return (<div className="space-y-4"><div className="overflow-x-auto rounded-2xl border border-line bg-card shadow-sm"><table className="w-full text-sm"><thead className="bg-card2 text-right text-xs text-hint"><tr><th className="p-3">سطح</th><th className="p-3">حداقل خرید ۱۲ ماه</th><th className="p-3">ضریب امتیاز</th></tr></thead>
    <tbody>{p.tiers.map((t: any) => <tr key={t.id} className="border-t border-line transition hover:bg-ov"><td className="p-3"><Badge tone="brand">{t.name}</Badge></td><td className="p-3">{money(t.min_spend_rials)}</td><td className="p-3 font-extrabold">×{faDigits(t.multiplier)}</td></tr>)}</tbody></table></div>
    <div className="flex flex-wrap gap-2 rounded-2xl bg-ov p-3"><Input placeholder="نام سطح" value={n.name} onChange={(e) => setN({ ...n, name: e.target.value })} /><Input placeholder="حداقل خرید (ریال)" value={n.min_spend_rials} onChange={(e) => setN({ ...n, min_spend_rials: e.target.value })} />
      <Input placeholder="ضریب" className="w-20" value={n.multiplier} onChange={(e) => setN({ ...n, multiplier: e.target.value })} /><Button disabled={!n.name} onClick={add}>افزودن</Button></div>
    <p className="text-xs text-hint">ارتقا فوری است؛ کاهش سطح فقط پس از پایان قفل ۱۲ ماهه و هر بار یک پله.</p></div>);
}

function Rules({ p, ok, bad }: P & { p: any }) {
  const [n, setN] = useState({ name: "", trigger: "purchase", points_fixed: "", multiplier: "" });
  async function add() { try { await api("/club/rules", { method: "POST", json: { name: n.name, trigger: n.trigger, points_fixed: n.points_fixed ? Number(n.points_fixed) : null, multiplier: n.multiplier ? Number(n.multiplier) : null, active: true, priority: 10 } }); setN({ name: "", trigger: "purchase", points_fixed: "", multiplier: "" }); ok("قانون افزوده شد"); } catch (e) { bad(e); } }
  async function toggle(r: any) { try { await api(`/club/rules/${r.id}`, { method: "PUT", json: { ...r, active: !r.active } }); ok("به‌روز شد"); } catch (e) { bad(e); } }
  async function del(id: string) { try { await api(`/club/rules/${id}`, { method: "DELETE" }); ok("حذف شد"); } catch (e) { bad(e); } }
  return (<div className="space-y-4"><div className="overflow-x-auto rounded-2xl border border-line bg-card shadow-sm"><table className="w-full text-sm"><tbody>{p.rules.map((r: any) => <tr key={r.id} className={`border-t border-line transition hover:bg-ov ${r.active ? "" : "opacity-60"}`}><td className="p-3 font-bold">{r.name}</td><td className="p-3"><Badge tone="info">{TRIGGERS[r.trigger] ?? r.trigger}</Badge></td>
    <td className="p-3">{r.points_fixed ? `${faDigits(r.points_fixed)} امتیاز` : ""}{r.multiplier ? ` ×${faDigits(r.multiplier)}` : ""}</td>
    <td className="p-3"><Button variant="ghost" onClick={() => toggle(r)}>{r.active ? "غیرفعال‌سازی" : "فعال‌سازی"}</Button><Button variant="ghost" onClick={() => del(r.id)}>حذف</Button></td></tr>)}</tbody></table></div>
    <div className="flex flex-wrap gap-2 rounded-2xl bg-ov p-3"><Input placeholder="نام" value={n.name} onChange={(e) => setN({ ...n, name: e.target.value })} />
      <select aria-label="رویداد" className="rounded-xl border border-line bg-field px-3 text-sm" value={n.trigger} onChange={(e) => setN({ ...n, trigger: e.target.value })}>{Object.entries(TRIGGERS).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select>
      <Input placeholder="امتیاز ثابت" className="w-28" value={n.points_fixed} onChange={(e) => setN({ ...n, points_fixed: e.target.value })} /><Input placeholder="ضریب" className="w-20" value={n.multiplier} onChange={(e) => setN({ ...n, multiplier: e.target.value })} />
      <Button disabled={!n.name} onClick={add}>افزودن</Button></div></div>);
}

function Campaigns({ ok, bad }: P) {
  const q = useQuery<any[]>({ queryKey: ["club-campaigns"], queryFn: () => api("/club/campaigns") });
  const qc = useQueryClient();
  const re = () => qc.invalidateQueries({ queryKey: ["club-campaigns"] });
  async function run(id: string) { try { const r = await api(`/club/campaigns/${id}/run`, { method: "POST" }); re(); ok(`اجرا شد: ${faDigits(r.sent ?? r.audience ?? 0)} نفر`); } catch (e) { bad(e); } }
  async function setStatus(c: any, status: string) { try { await api(`/club/campaigns/${c.id}`, { method: "PUT", json: { name: c.name, audience: c.audience, reward: c.reward, message: c.message, schedule: c.schedule, status } }); re(); } catch (e) { bad(e); } }
  return (<div className="grid gap-3 md:grid-cols-2">{(q.data ?? []).map((c) => <div key={c.id} className="space-y-2 rounded-2xl border border-line bg-card p-4 text-sm shadow-sm transition hover:shadow-md">
    <div className="flex items-center gap-2"><b>{c.name}</b><Badge tone={c.status === "active" ? "green" : "stone"}>{c.status === "draft" ? "پیش‌نویس" : c.status === "active" ? "فعال" : c.status === "paused" ? "متوقف" : "انجام‌شده"}</Badge></div>
    <p className="text-xs text-hint">{c.message}</p><p className="text-xs text-hint">استفاده: <Num>{c.stats?.redeemed ?? 0}</Num><span className="mx-1">|</span>درآمد: <Num>{money(c.stats?.revenue ?? 0)}</Num></p>
    <div className="flex gap-2"><Button variant="ghost" onClick={() => run(c.id)}>اجرا همین حالا</Button>
      <Button variant="ghost" onClick={() => setStatus(c, c.status === "active" ? "paused" : "active")}>{c.status === "active" ? "توقف" : "فعال‌سازی"}</Button></div></div>)}</div>);
}

function Terms({ p, ok, bad }: P & { p: any }) {
  const [t, setT] = useState<string>(p.settings?.terms ?? "");
  async function save() { try { await api("/club/program", { method: "PUT", json: { settings: { terms: t } } }); ok("ذخیره شد"); } catch (e) { bad(e); } }
  return (<div className="max-w-2xl space-y-3 rounded-2xl border border-line bg-card p-5 shadow-sm"><Label htmlFor="t">متن قوانین باشگاه (در پورتال عضو نمایش داده می‌شود)</Label>
    <textarea id="t" rows={10} className="w-full rounded-xl border border-line bg-field p-3 text-sm" value={t} onChange={(e) => setT(e.target.value)} /><Button onClick={save}>ذخیره</Button></div>);
}
