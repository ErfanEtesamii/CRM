"use client";
// Settings → SMS (SPEC 7.7): lines with connection test, templates (Didar converter), inbound rules builder,
// bulk rules (approval threshold, reviewers, quiet hours).
import { useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ApiError } from "@/lib/api";
import { toAsciiDigits } from "@/lib/fa";
import { useSmsLines, useSmsMeta, useSmsTemplates } from "@/lib/sms";
import { useUsers } from "@/lib/pipelines";
import { Badge, Button, Input, Label, Num, Select, Switch, ListSkeleton } from "@/components/ui";
import { ToggleChip } from "@/components/ui/toggle-chip";
import { PageHeader } from "@/components/ui/page-header";
import { SegTabs } from "@/components/ui/seg-tabs";
import { Inbox, Megaphone, MessageSquareText, Smartphone, type LucideIcon } from "lucide-react";

const ICONS: Record<string, LucideIcon> = { lines: Smartphone, templates: MessageSquareText, rules: Inbox, bulk: Megaphone };
const TABS = [["lines", "خط‌ها"], ["templates", "پیامک‌های آماده"], ["rules", "قوانین پیامک ورودی"], ["bulk", "قوانین ارسال انبوه"]] as const;

export default function SmsSettings() {
  const [tab, setTab] = useState<string>("lines");
  const [msg, setMsg] = useState<{ tone: "ok" | "err"; text: string } | null>(null);
  const ok = (text: string) => setMsg({ tone: "ok", text });
  const bad = (e: unknown) => setMsg({ tone: "err", text: e instanceof ApiError ? e.message : "خطا" });
  return (
    <div className="space-y-4">
      <PageHeader title="تنظیمات پیامک" description="خط‌های ارسال، پیامک‌های آماده، قوانین پیامک ورودی و محدودیت‌های ارسال انبوه." />
      <SegTabs value={tab} onChange={(k) => { setTab(k); setMsg(null); }} items={TABS.map(([k, l]) => ({ key: k, label: l, icon: ICONS[k] }))} />
      {msg && <p role={msg.tone === "err" ? "alert" : "status"} className={`rounded-xl px-4 py-3 text-sm ${msg.tone === "err" ? "bg-danger-soft text-danger" : "bg-success-soft text-success"}`}>{msg.text}</p>}
      {tab === "lines" && <Lines ok={ok} bad={bad} />}
      {tab === "templates" && <Templates ok={ok} bad={bad} />}
      {tab === "rules" && <Rules ok={ok} bad={bad} />}
      {tab === "bulk" && <Bulk ok={ok} bad={bad} />}
    </div>
  );
}
type P = { ok: (t: string) => void; bad: (e: unknown) => void };

function Lines({ ok, bad }: P) {
  const qc = useQueryClient();
  const lines = useSmsLines();
  const meta = useSmsMeta();
  const [n, setN] = useState({ name: "", driver: "android_gateway", number: "" });
  const inv = () => qc.invalidateQueries({ queryKey: ["sms-lines"] });
  async function save(l: any, patch: any) { try { await api(`/sms/lines/${l.id}`, { method: "PATCH", json: patch }); inv(); ok("ذخیره شد"); } catch (e) { bad(e); } }
  async function test(l: any) { try { const r = await api(`/sms/lines/${l.id}/test`, { method: "POST" }); r.ok ? ok(`اتصال «${l.name}» برقرار است`) : bad(new ApiError(0, "اتصال برقرار نشد؛ نشانی گوشی یا گیت‌وی را بررسی کنید")); } catch (e) { bad(e); } }
  async function add() { try { await api("/sms/lines", { method: "POST", json: n }); setN({ name: "", driver: "android_gateway", number: "" }); inv(); ok("خط افزوده شد"); } catch (e) { bad(e); } }
  return (
    <div className="space-y-4">
      {(lines.data?.items ?? []).map((l) => <LineCard key={l.id} l={l} save={save} test={test} drivers={meta.data?.drivers ?? {}} />)}
      <div className="grid gap-2 rounded-2xl border border-line bg-card p-4 shadow-sm md:grid-cols-4">
        <div><Label>نام خط جدید</Label><Input aria-label="نام خط جدید" value={n.name} onChange={(e) => setN({ ...n, name: e.target.value })} /></div>
        <div><Label>نوع</Label><Select aria-label="نوع خط" className="w-full" value={n.driver} onChange={(e) => setN({ ...n, driver: e.target.value })}>
          {Object.entries(meta.data?.drivers ?? {}).map(([k, v]) => <option key={k} value={k}>{v as string}</option>)}</Select></div>
        <div><Label>شماره خط</Label><Input dir="ltr" aria-label="شماره خط" value={n.number} onChange={(e) => setN({ ...n, number: e.target.value })} /></div>
        <div className="flex items-end"><Button onClick={add} disabled={!n.name.trim()}>افزودن خط</Button></div>
      </div>
    </div>
  );
}

function LineCard({ l, save, test, drivers }: { l: any; save: (l: any, p: any) => void; test: (l: any) => void; drivers: Record<string, string> }) {
  const [c, setC] = useState<any>(l.config ?? {});
  const [interval, setInterval_] = useState(String(l.send_interval_sec));
  const f = (k: string, label: string, ltr = true) => <div><Label>{label}</Label><Input dir={ltr ? "ltr" : undefined} aria-label={`${label} ${l.name}`} value={c[k] ?? ""} onChange={(e) => setC({ ...c, [k]: e.target.value })} /></div>;
  const gateway = l.driver === "android_gateway";
  return (
    <div className="relative space-y-3 overflow-hidden rounded-2xl border border-line bg-card p-4 pt-5 shadow-sm" data-testid="sms-line"><span className="absolute inset-x-0 top-0 h-1.5" style={{ background: l.active ? "var(--green-deco)" : "var(--hint)" }} aria-hidden />
      <div className="flex flex-wrap items-center gap-2"><b>{l.name}</b><Badge tone={l.active ? "green" : "stone"}>{l.active ? "فعال" : "غیرفعال"}</Badge>{l.is_default && <Badge tone="brand">پیش‌فرض</Badge>}<span className="text-xs text-hint">{drivers[l.driver] ?? l.driver}</span></div>
      <div className="grid gap-2 md:grid-cols-3">
        {gateway ? <>{f("local_url", "نشانی محلی گوشی (Local)")}{f("cloud_url", "نشانی ابری (Cloud)")}{f("username", "نام کاربری")}{f("password", "رمز")}</>
          : ["kavenegar", "smsir", "ippanel", "ghasedak"].includes(l.driver) ? <>{f("api_key", "کلید API")}{f("sender", "شماره فرستنده")}</>
          : l.driver === "panel_modirpayamak" ? <>{f("api_key", "توکن API")}{f("sender", "شماره خط فرستنده")}</>
          : l.driver === "custom_http" ? <>{f("api_url", "نشانی API")}{f("method", "متد (POST یا GET)")}{f("body_type", "نوع بدنه (json یا form)")}{f("api_key", "کلید API")}{f("sender", "شماره فرستنده")}{f("headers", "هدرها (JSON)")}{f("body", "بدنه‌ی درخواست (JSON)")}<p className="text-xs text-hint md:col-span-3">متغیرها: <span dir="ltr">{"{to} {text} {sender} {api_key}"}</span>. کلید را فقط در خانه‌ی «کلید API» بنویسید و در بقیه از <span dir="ltr">{"{api_key}"}</span> استفاده کنید.</p></>
          : l.driver === "melipayamak" ? <>{f("username", "نام کاربری پنل")}{f("password", "رمز / کلید API")}{f("sender", "شماره فرستنده")}</>
          : <>{f("api_url", "نشانی سرویس")}{f("username", "نام کاربری")}{f("password", "رمز / کلید")}{f("sender", "شماره فرستنده")}</>}
        <div><Label>فاصله‌ی ارسال (ثانیه)</Label><Input dir="ltr" aria-label={`فاصله ${l.name}`} value={interval} onChange={(e) => setInterval_(toAsciiDigits(e.target.value))} /></div>
      </div>
      {gateway && l.config?.webhook_token && <p className="text-xs text-hint" dir="ltr">Webhook: {`{PUBLIC_URL}/api/v1/sms/webhook/${l.id}/<token>`} (token در تنظیمات گیت‌وی ثبت می‌شود)</p>}
      <div className="flex flex-wrap items-center gap-3 text-sm">
        <span className="inline-flex items-center gap-2 rounded-xl bg-ov px-3 py-1.5"><Switch label="فعال" checked={l.active} onChange={(v) => save(l, { active: v })} />فعال</span>
        <span className="inline-flex items-center gap-2 rounded-xl bg-ov px-3 py-1.5"><Switch label="دریافت پیامک ورودی" checked={l.receives_inbound} onChange={(v) => save(l, { receives_inbound: v })} />دریافت پیامک ورودی</span>
        {!l.is_default && <Button variant="outline" onClick={() => save(l, { is_default: true })}>پیش‌فرض شود</Button>}
        <Button variant="outline" onClick={() => test(l)}>تست اتصال</Button>
        <Button onClick={() => save(l, { config: c, send_interval_sec: Number(interval) || 0 })}>ذخیره</Button>
      </div>
    </div>
  );
}

function Templates({ ok, bad }: P) {
  const qc = useQueryClient();
  const meta = useSmsMeta();
  const tpls = useSmsTemplates();
  const [f, setF] = useState({ title: "", kind: "canned_reply", body: "" });
  const [prev, setPrev] = useState<any>(null);
  useEffect(() => {
    if (!f.body.trim()) { setPrev(null); return; }
    const t = setTimeout(() => api("/sms/templates/preview", { method: "POST", json: { body: f.body } }).then(setPrev).catch(() => setPrev(null)), 300);
    return () => clearTimeout(t);
  }, [f.body]);
  async function add() { try { const r = await api("/sms/templates", { method: "POST", json: f }); setF({ title: "", kind: "canned_reply", body: "" }); qc.invalidateQueries({ queryKey: ["sms-templates"] }); ok(r.unconverted?.length ? `ذخیره شد؛ این موارد تبدیل نشد: ${r.unconverted.join("، ")}` : "پیامک آماده ذخیره شد"); } catch (e) { bad(e); } }
  async function del(id: string) { try { await api(`/sms/templates/${id}`, { method: "DELETE" }); qc.invalidateQueries({ queryKey: ["sms-templates"] }); } catch (e) { bad(e); } }
  return (
    <div className="space-y-3">
      <div className="space-y-2 rounded-2xl border border-line bg-card p-4 shadow-sm">
        <div className="grid gap-2 md:grid-cols-2">
          <div><Label>عنوان</Label><Input aria-label="عنوان پیامک آماده" value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} /></div>
          <div><Label>نوع</Label><Select aria-label="نوع پیامک آماده" className="w-full" value={f.kind} onChange={(e) => setF({ ...f, kind: e.target.value })}>
            {Object.entries(meta.data?.template_kinds ?? {}).map(([k, v]) => <option key={k} value={k}>{v as string}</option>)}</Select></div>
        </div>
        <div><Label>متن (متغیرهای دیدار مثل [*contact.FirstName*] خودکار تبدیل می‌شوند)</Label>
          <textarea aria-label="متن پیامک آماده" rows={3} value={f.body} onChange={(e) => setF({ ...f, body: e.target.value })} className="w-full rounded-xl border border-line bg-field p-3 text-sm" /></div>
        <div className="flex flex-wrap gap-1">{Object.entries(meta.data?.placeholders ?? {}).map(([k, v]) => <button key={k} className="rounded-full border border-line bg-ov px-3 py-1 text-xs transition hover:bg-brand-soft hover:text-brand" onClick={() => setF({ ...f, body: `${f.body}{{${k}}}` })}>{v as string}</button>)}</div>
        {prev && <p className="text-xs text-hint"><Num>{prev.chars}</Num> نویسه<span className="mx-1">|</span><Num>{prev.parts}</Num> بخش</p>}
        <Button onClick={add} disabled={!f.title.trim() || !f.body.trim()}>افزودن</Button>
      </div>
      {(tpls.data?.items ?? []).map((t) => <div key={t.id} className="flex items-start justify-between gap-2 rounded-xl border border-line bg-card p-3 text-sm">
        <div><b>{t.title}</b> <Badge>{t.kind_label}</Badge><p className="text-hint" dir="auto">{t.body}</p></div>
        <button className="text-danger" onClick={() => del(t.id)} aria-label={`حذف ${t.title}`}>حذف</button></div>)}
    </div>
  );
}

const ACTIONS: Record<string, string> = { add_sender_as_person: "ثبت فرستنده به‌عنوان شخص", auto_reply: "پاسخ خودکار", forward: "ارسال برای شماره‌های دیگر", call_url: "فراخوانی آدرس (Webhook)", extract_email_to_profile: "ثبت ایمیل در پرونده", create_case: "ایجاد کارت", club_join: "عضویت در باشگاه" };
function Rules({ ok, bad }: P) {
  const qc = useQueryClient();
  const meta = useSmsMeta();
  const tpls = useSmsTemplates();
  const rules = useQuery<{ items: any[] }>({ queryKey: ["sms-rules"], queryFn: () => api("/sms/rules") });
  const [f, setF] = useState<any>({ title: "", match_kind: "contains", match_text: "", prefixes: "", must_contact: false, actions: [] as any[] });
  const inv = () => qc.invalidateQueries({ queryKey: ["sms-rules"] });
  const addAct = (kind: string) => kind && setF({ ...f, actions: [...f.actions, { kind }] });
  const setAct = (i: number, p: any) => setF({ ...f, actions: f.actions.map((a: any, j: number) => (j === i ? { ...a, ...p } : a)) });
  async function add() {
    try {
      await api("/sms/rules", { method: "POST", json: { title: f.title, match_kind: f.match_kind, match_text: f.match_text, sender_prefixes: toAsciiDigits(f.prefixes).split(/[\s,،]+/).filter(Boolean), sender_must_be_contact: f.must_contact,
        actions: f.actions.map((a: any) => ({ ...a, numbers: a.numbers ? toAsciiDigits(a.numbers).split(/[\s,،]+/).filter(Boolean) : undefined })), order: (rules.data?.items.length ?? 0) + 1 } });
      setF({ title: "", match_kind: "contains", match_text: "", prefixes: "", must_contact: false, actions: [] }); inv(); ok("قانون ذخیره شد");
    } catch (e) { bad(e); }
  }
  async function toggle(r: any) { await api(`/sms/rules/${r.id}`, { method: "PATCH", json: { active: !r.active } }); inv(); }
  async function del(r: any) { await api(`/sms/rules/${r.id}`, { method: "DELETE" }); inv(); }
  return (
    <div className="space-y-3">
      <div className="space-y-2 rounded-2xl border border-line bg-card p-4 shadow-sm">
        <div className="grid gap-2 md:grid-cols-4">
          <div><Label>عنوان قانون</Label><Input aria-label="عنوان قانون" value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} /></div>
          <div><Label>شرط متن</Label><Select aria-label="شرط متن" className="w-full" value={f.match_kind} onChange={(e) => setF({ ...f, match_kind: e.target.value })}>
            {Object.entries(meta.data?.match_kinds ?? {}).map(([k, v]) => <option key={k} value={k}>{v as string}</option>)}</Select></div>
          <div><Label>متن</Label><Input aria-label="متن شرط" value={f.match_text} onChange={(e) => setF({ ...f, match_text: e.target.value })} /></div>
          <div><Label>پیش‌شماره فرستنده</Label><Input dir="ltr" aria-label="پیش‌شماره" placeholder="0912, 0935" value={f.prefixes} onChange={(e) => setF({ ...f, prefixes: e.target.value })} /></div>
        </div>
        <ToggleChip checked={f.must_contact} onChange={(v) => setF({ ...f, must_contact: v })}>فقط اگر فرستنده در مخاطبان باشد</ToggleChip>
        {f.actions.map((a: any, i: number) => <div key={i} className="flex flex-wrap items-center gap-2 rounded bg-card p-2 text-sm">
          <b>{ACTIONS[a.kind]}</b>
          {a.kind === "auto_reply" && <Select aria-label="قالب پاسخ" value={a.template_id ?? ""} onChange={(e) => setAct(i, { template_id: e.target.value })}><option value="">قالب…</option>{(tpls.data?.items ?? []).map((t) => <option key={t.id} value={t.id}>{t.title}</option>)}</Select>}
          {a.kind === "forward" && <Input dir="ltr" aria-label="شماره‌ها" className="max-w-xs" placeholder="09…" value={a.numbers ?? ""} onChange={(e) => setAct(i, { numbers: e.target.value })} />}
          {a.kind === "call_url" && <Input dir="ltr" aria-label="آدرس" className="max-w-sm" placeholder="https://…" value={a.url ?? ""} onChange={(e) => setAct(i, { url: e.target.value })} />}
          <button className="text-danger" onClick={() => setF({ ...f, actions: f.actions.filter((_: any, j: number) => j !== i) })}>×</button></div>)}
        <Select aria-label="افزودن عمل" value="" onChange={(e) => addAct(e.target.value)}><option value="">افزودن عمل…</option>{Object.entries(ACTIONS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select>
        <div><Button onClick={add} disabled={!f.title.trim() || f.actions.length === 0}>ذخیره‌ی قانون</Button></div>
      </div>
      {(rules.data?.items ?? []).map((r) => <div key={r.id} data-testid="sms-rule" className="flex items-center justify-between rounded-xl border border-line bg-card p-3 text-sm">
        <div><b>{r.title}</b> <span className="text-hint">{meta.data?.match_kinds?.[r.match_kind]} «{r.match_text}» ← {r.actions.map((a: any) => ACTIONS[a.kind ?? a.type]).join("، ")}</span></div>
        <div className="flex gap-3"><button onClick={() => toggle(r)}>{r.active ? "غیرفعال" : "فعال"}</button><button className="text-danger" onClick={() => del(r)}>حذف</button></div></div>)}
    </div>
  );
}

function Bulk({ ok, bad }: P) {
  const qc = useQueryClient();
  const users = useUsers();
  const q = useQuery<any>({ queryKey: ["sms-settings"], queryFn: () => api("/sms/settings") });
  const [f, setF] = useState<any>(null);
  useEffect(() => { if (q.data && !f) setF(q.data); }, [q.data, f]);
  if (!f) return <ListSkeleton rows={6} />;
  const toggle = (k: string, id: string) => setF({ ...f, [k]: f[k].includes(id) ? f[k].filter((x: string) => x !== id) : [...f[k], id] });
  async function save() {
    try { await api("/sms/settings", { method: "PUT", json: { ...f, bulk_approval_threshold: Number(toAsciiDigits(String(f.bulk_approval_threshold))) || 1, max_attempts: Number(toAsciiDigits(String(f.max_attempts))) || 3 } }); qc.invalidateQueries({ queryKey: ["sms-settings"] }); ok("تنظیمات ذخیره شد"); } catch (e) { bad(e); }
  }
  const who = (k: string, label: string) => <div><Label>{label}</Label><div className="flex flex-wrap gap-2">{(users.data ?? []).filter((u: any) => !u.deleted_at || f[k].includes(u.id)).map((u: any) => <ToggleChip key={u.id} checked={f[k].includes(u.id)} onChange={() => toggle(k, u.id)}>{u.full_name ?? u.name ?? u.email}</ToggleChip>)}</div></div>;
  return (
    <div className="space-y-3 rounded-2xl border border-line bg-card p-5 shadow-sm">
      <div className="grid gap-3 md:grid-cols-4">
        <div><Label>سقف ارسال بدون تأیید (تعداد گیرنده)</Label><Input dir="ltr" aria-label="سقف تأیید" value={f.bulk_approval_threshold} onChange={(e) => setF({ ...f, bulk_approval_threshold: e.target.value })} /></div>
        <div><Label>شروع ساعت سکوت</Label><Input dir="ltr" aria-label="شروع سکوت" value={f.quiet_start} onChange={(e) => setF({ ...f, quiet_start: toAsciiDigits(e.target.value) })} /></div>
        <div><Label>پایان ساعت سکوت</Label><Input dir="ltr" aria-label="پایان سکوت" value={f.quiet_end} onChange={(e) => setF({ ...f, quiet_end: toAsciiDigits(e.target.value) })} /></div>
        <div><Label>حداکثر دفعات تلاش</Label><Input dir="ltr" aria-label="دفعات تلاش" value={f.max_attempts} onChange={(e) => setF({ ...f, max_attempts: e.target.value })} /></div>
      </div>
      {who("reviewers", "بازبین‌های نام گیرندگان")}
      {who("report_recipients", "دریافت‌کنندگان گزارش و اعلان")}
      <p className="text-xs text-hint">پیامک‌های تبلیغاتی در ساعت سکوت ارسال نمی‌شوند؛ کد تأیید و پیامک‌های تراکنشی مشمول نیستند.</p>
      <Button onClick={save}>ذخیره</Button>
    </div>
  );
}
