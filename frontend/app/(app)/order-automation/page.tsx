"use client";
// Order automation: the embedded Order Sync engine — status and control, its Telegram / Bale bots, SMS and options.
import { useEffect, useState } from "react";
import Link from "next/link";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { faDigits } from "@/lib/fa";
import { jDateTime } from "@/lib/jalali";
import { Activity, Bot, MessageSquare, SlidersHorizontal } from "lucide-react";
import { Badge, Button, Card, Empty, Input, Label, ListSkeleton, Select, Switch, Textarea, useToast } from "@/components/ui";
import { PageHeader } from "@/components/ui/page-header";
import { SegTabs } from "@/components/ui/seg-tabs";

const SOURCES: Record<string, string> = {
  tapsishop: "تپسی‌شاپ", digikala: "دیجی‌کالا", digikala2: "دیجی‌کالا (فروشگاه دوم)", digikala_warehouse: "ارسال به انبار دیجی‌کالا",
  basalam: "باسلام", snappshop: "اسنپ‌شاپ", snappshop2: "اسنپ‌شاپ (حساب دوم)", farazhonar: "سایت",
};

type Settings = any;
type Save = (patch: Record<string, unknown>) => Promise<boolean>;

function Toggle({ label, hint, checked, onChange }: { label: string; hint?: string; checked: boolean; onChange: (v: boolean) => void }) {
  return (
    <div className="flex items-start gap-3 rounded-xl bg-ov px-3 py-2">
      <Switch label={label} checked={checked} onChange={onChange} />
      <span className="text-sm"><b className="block font-medium">{label}</b>{hint && <span className="text-xs text-hint">{hint}</span>}</span>
    </div>
  );
}

function Text({ label, value, onChange, ...p }: { label: string; value: string | number; onChange: (v: string) => void; placeholder?: string; type?: string; rtl?: boolean }) {
  const { rtl, ...rest } = p;
  return <label className="block text-sm"><span className="mb-1 block font-medium text-hint">{label}</span><Input dir={rtl ? "rtl" : "ltr"} autoComplete="off" value={value} onChange={(e) => onChange(e.target.value)} {...rest} /></label>;
}

function Status() {
  const q = useQuery<any>({ queryKey: ["ordersync-status"], queryFn: () => api("/ordersync/status"), refetchInterval: 5000 });
  const s = q.data;
  if (!s) return <ListSkeleton rows={4} />;
  return (
    <div className="space-y-3">
      {s.enabled && !s.runner_alive && <Card className="border-warning bg-warning-soft text-sm">سرویس اجراکننده در دسترس نیست. کانتینر <span dir="ltr" className="font-mono">ordersync</span> را اجرا کنید.</Card>}
      {s.warnings.length > 0 && <Card title="موارد نیازمند توجه"><ul className="list-disc space-y-1 pr-5 text-sm text-warning">{s.warnings.map((w: string) => <li key={w}>{w}</li>)}</ul></Card>}
      <Card title="سفارش‌های ثبت‌شده">
        {s.sources.length === 0 ? <p className="text-sm text-hint">هنوز سفارشی ثبت نشده است.</p> : (
          <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4">{s.sources.map((r: any) => (
            <div key={r.source} className="rounded-xl bg-ov p-3"><p className="text-sm text-hint">{SOURCES[r.source] ?? r.source}</p><p className="text-2xl font-extrabold">{faDigits(r.count)}</p><p className="text-xs text-hint">آخرین: {jDateTime(r.last_at)}</p></div>
          ))}</div>
        )}
        <Link href="/deals" className="mt-3 inline-block text-sm text-brand">دیدن معاملات</Link>
      </Card>
      <Card title="گزارش اجرای سرویس"><pre dir="ltr" className="max-h-96 overflow-auto whitespace-pre-wrap rounded-lg bg-ov p-3 text-left font-mono text-[11px] leading-5">{s.log || "—"}</pre></Card>
    </div>
  );
}

function Messenger({ name, title, value, save }: { name: "telegram" | "bale"; title: string; value: any; save: Save }) {
  const [v, setV] = useState({ ...value, chats: value.chats.length ? value.chats : [{ id: "", name: "" }] });
  const chat = (i: number, key: "id" | "name", text: string) => setV({ ...v, chats: v.chats.map((c: any, j: number) => j === i ? { ...c, [key]: text } : c) });
  return (
    <Card title={title} className="space-y-3">
      <Toggle label={`ارسال پیام‌ها به ${title}`} checked={v.enabled} onChange={(enabled) => setV({ ...v, enabled })} />
      <Text label="توکن ربات" type="password" value={v.token} placeholder={value.has_token ? "ثبت شده، برای تغییر بنویسید" : ""} onChange={(token) => setV({ ...v, token })} />
      <div className="space-y-2">
        <Label>گیرندگان (شناسه چت و نام)</Label>
        {v.chats.map((c: any, i: number) => (
          <div key={i} className="flex gap-2">
            <Input aria-label={`شناسه چت ${i + 1} ${title}`} dir="ltr" placeholder="123456789" value={c.id} onChange={(e) => chat(i, "id", e.target.value)} />
            <Input aria-label={`نام ${i + 1} ${title}`} placeholder="نام" value={c.name} onChange={(e) => chat(i, "name", e.target.value)} />
          </div>
        ))}
        {v.chats.length < 10 && <Button variant="link" onClick={() => setV({ ...v, chats: [...v.chats, { id: "", name: "" }] })}>افزودن گیرنده</Button>}
      </div>
      {name === "telegram" && <Text label="گزارش‌گیری این شناسه‌ها به بقیه اعلام نشود (با ویرگول)" value={v.owner_chat_ids} onChange={(owner_chat_ids) => setV({ ...v, owner_chat_ids })} />}
      <Button onClick={async () => { const { has_token: _, ...body } = v; if (await save({ [name]: body })) setV((x: any) => ({ ...x, token: "" })); }}>ذخیره</Button>
    </Card>
  );
}

function SmsSettings({ s, save }: { s: Settings; save: Save }) {
  const [c, setC] = useState(s.customer_sms);
  const [e, setE] = useState({ ...s.express, recipients: s.express.recipients.length ? s.express.recipients : [{ phone: "", name: "" }] });
  const set = (patch: any) => setC({ ...c, ...patch });
  const rec = (i: number, key: "phone" | "name", text: string) => setE({ ...e, recipients: e.recipients.map((r: any, j: number) => j === i ? { ...r, [key]: text } : r) });
  return (
    <div className="grid gap-3 lg:grid-cols-2">
      <Card title="پیامک سفارش اکسپرس (به همکاران)" className="space-y-3">
        <p className="text-xs text-hint">توکن و خط مدیر پیامک را در <Link className="text-brand" href="/api-panel">پنل API</Link> وارد کنید.</p>
        {e.recipients.map((r: any, i: number) => (
          <div key={i} className="flex gap-2">
            <Input aria-label={`شماره گیرنده اکسپرس ${i + 1}`} dir="ltr" placeholder="09120000000" value={r.phone} onChange={(ev) => rec(i, "phone", ev.target.value)} />
            <Input aria-label={`نام گیرنده اکسپرس ${i + 1}`} placeholder="نام" value={r.name} onChange={(ev) => rec(i, "name", ev.target.value)} />
          </div>
        ))}
        <Button variant="link" onClick={() => setE({ ...e, recipients: [...e.recipients, { phone: "", name: "" }] })}>افزودن گیرنده</Button>
        <div className="grid gap-2 sm:grid-cols-2">
          <Text rtl label="شهر مبدأ" value={e.origin} onChange={(origin) => setE({ ...e, origin })} />
          <Text rtl label="مبدأ اسنپ‌شاپ دوم" value={e.origin_snappshop2} onChange={(v) => setE({ ...e, origin_snappshop2: v })} />
        </div>
        <Button onClick={() => save({ express: e })}>ذخیره</Button>
      </Card>
      <Card title="پیامک ۱ به مشتری (سیم‌کارت شرکت)" className="space-y-3">
        <Toggle label="فعال" hint="تا وقتی سرویس قدیمی روی سرور روشن است فعال نکنید تا مشتری دو پیامک نگیرد." checked={c.enabled} onChange={(enabled) => set({ enabled })} />
        <Toggle label="آزمایشی (بدون ارسال واقعی)" checked={c.dry_run} onChange={(dry_run) => set({ dry_run })} />
        <Toggle label="تأیید پیش از ارسال دستی" checked={c.confirm} onChange={(confirm) => set({ confirm })} />
        <div className="grid gap-2 sm:grid-cols-2">
          <label className="block text-sm"><span className="mb-1 block font-medium text-hint">روش</span><Select className="w-full" value={c.mode} onChange={(ev) => set({ mode: ev.target.value })}><option value="manual">دستی از داخل ربات</option><option value="auto">خودکار</option></Select></label>
          <label className="block text-sm"><span className="mb-1 block font-medium text-hint">مسیر گوشی</span><Select className="w-full" value={c.route_mode} onChange={(ev) => set({ route_mode: ev.target.value })}><option value="cloud">فقط ابری</option><option value="local">محلی ثابت و ابری</option><option value="ask">پرسیدن آی‌پی گوشی</option></Select></label>
          <Text label="تأخیر (ساعت)" value={c.delay_hours} onChange={(delay_hours) => set({ delay_hours })} />
          <Text label="سقف روزانه" value={c.daily_cap} onChange={(daily_cap) => set({ daily_cap })} />
          <Text label="شروع ساعت سکوت" value={c.quiet_start} onChange={(quiet_start) => set({ quiet_start })} />
          <Text label="پایان ساعت سکوت" value={c.quiet_end} onChange={(quiet_end) => set({ quiet_end })} />
          <Text label="شناسه چت اپراتورها (با ویرگول)" value={c.operator_chat_ids} placeholder="123456, bale:123456" onChange={(operator_chat_ids) => set({ operator_chat_ids })} />
          <Text label="شناسه چت مسئول IP گوشی" value={c.ip_chat_id} onChange={(ip_chat_id) => set({ ip_chat_id })} />
          <Text label="شماره‌ی آزمایش" value={c.test_phone} onChange={(test_phone) => set({ test_phone })} />
          <Text label="فقط این منابع (خالی یعنی همه)" value={c.platforms} placeholder="basalam,snappshop" onChange={(platforms) => set({ platforms })} />
        </div>
        <Button onClick={() => save({ customer_sms: c })}>ذخیره</Button>
      </Card>
    </div>
  );
}

function Options({ s, users, save }: { s: Settings; users: { id: string; name: string }[]; save: Save }) {
  const [v, setV] = useState({ poll_interval: String(s.poll_interval), dry_run: s.dry_run, deal_poll: s.deal_poll, digikala_warehouse: s.digikala_warehouse, owner_id: s.owner_id });
  const [extra, setExtra] = useState(Object.entries(s.extra_env).map(([k, val]) => `${k}=${val}`).join("\n"));
  const toast = useToast();
  async function submit() {
    const extra_env: Record<string, string> = {};
    for (const line of extra.split("\n").map((l) => l.trim()).filter(Boolean)) {
      const i = line.indexOf("=");
      if (i < 1) { toast.error(`خط نامعتبر: ${line}`); return; }
      extra_env[line.slice(0, i).trim()] = line.slice(i + 1).trim();
    }
    await save({ ...v, poll_interval: Number(v.poll_interval) || 120, extra_env });
  }
  return (
    <Card className="max-w-3xl space-y-3">
      <Toggle label="اعلان معاملات دستی" hint="معامله‌هایی که دستی در کاریز سفارشات ثبت می‌شوند هم در ربات اعلام شوند." checked={v.deal_poll} onChange={(deal_poll) => setV({ ...v, deal_poll })} />
      <Toggle label="ارسال به انبار دیجی‌کالا" checked={v.digikala_warehouse} onChange={(digikala_warehouse) => setV({ ...v, digikala_warehouse })} />
      <Toggle label="اجرای آزمایشی" hint="سفارش‌ها خوانده می‌شوند ولی چیزی ثبت نمی‌شود." checked={v.dry_run} onChange={(dry_run) => setV({ ...v, dry_run })} />
      <div className="grid gap-2 sm:grid-cols-2">
        <Text label="فاصله‌ی بررسی سفارش‌ها (ثانیه)" value={v.poll_interval} onChange={(poll_interval) => setV({ ...v, poll_interval })} />
        <label className="block text-sm"><span className="mb-1 block font-medium text-hint">مسئول سفارش‌ها</span>
          <Select className="w-full" value={v.owner_id} onChange={(e) => setV({ ...v, owner_id: e.target.value })}><option value="">مالک سیستم</option>{users.map((u) => <option key={u.id} value={u.id}>{u.name}</option>)}</Select></label>
      </div>
      <label className="block text-sm"><span className="mb-1 block font-medium text-hint">تنظیمات پیشرفته (هر خط یک متغیر)</span>
        <Textarea dir="ltr" rows={4} value={extra} onChange={(e) => setExtra(e.target.value)} placeholder="CUSTOMER_SMS_MAX_PER_CYCLE=3" /></label>
      <Button onClick={submit}>ذخیره</Button>
    </Card>
  );
}

export default function OrderAutomation() {
  const qc = useQueryClient();
  const toast = useToast();
  const [tab, setTab] = useState("status");
  useEffect(() => { const t = new URLSearchParams(window.location.search).get("tab"); if (t) setTab(t); }, []);
  const q = useQuery<any>({ queryKey: ["ordersync-settings"], queryFn: () => api("/ordersync/settings") });
  const st = useQuery<any>({ queryKey: ["ordersync-status"], queryFn: () => api("/ordersync/status"), refetchInterval: 5000, enabled: !!q.data });
  const save: Save = async (patch) => {
    try {
      await api("/ordersync/settings", { method: "PUT", json: patch });
      await qc.invalidateQueries({ queryKey: ["ordersync-settings"] });
      toast.success("ذخیره شد");
      return true;
    } catch (e) { toast.error((e as Error).message); return false; }
  };
  async function control(action: "start" | "stop" | "restart") {
    try { await api(`/ordersync/${action}`, { method: "POST" }); await qc.invalidateQueries({ queryKey: ["ordersync-status"] }); }
    catch (e) { toast.error((e as Error).message); }
  }
  const s = st.data;
  const badge = !s ? null : s.running ? <Badge tone="success">در حال اجرا</Badge> : s.enabled ? <Badge tone="warning">در انتظار اجرا</Badge> : <Badge>متوقف</Badge>;
  const header = (
    <PageHeader title="اتوماسیون سفارشات" description="سفارش فروشگاه‌ها را می‌گیرد، در کاریز «سفارشات» ثبت می‌کند و خبرش را به تلگرام و بله می‌فرستد."
      tabs={q.data && <div className="space-y-3">
        <div className="flex flex-wrap items-center gap-2">
          {s?.enabled ? <><Button variant="danger" onClick={() => control("stop")}>توقف</Button><Button variant="outline" onClick={() => control("restart")}>راه‌اندازی دوباره</Button></>
            : <Button onClick={() => control("start")}>شروع</Button>}
          {badge}
        </div>
        <SegTabs value={tab} onChange={setTab} items={[{ key: "status", label: "وضعیت", icon: Activity }, { key: "bots", label: "تلگرام و بله", icon: Bot }, { key: "sms", label: "پیامک‌ها", icon: MessageSquare }, { key: "options", label: "تنظیمات", icon: SlidersHorizontal }]} />
      </div>} />
  );
  if (q.error) return <div>{header}<Empty title="دسترسی ندارید" hint={(q.error as Error).message} /></div>;
  if (!q.data) return <div>{header}<ListSkeleton rows={6} /></div>;
  const cfg = q.data.settings;
  return (
    <div className="max-w-6xl space-y-4">
      {header}
      {tab === "status" && <Status />}
      {tab === "bots" && <div className="grid gap-3 lg:grid-cols-2"><Messenger name="telegram" title="تلگرام" value={cfg.telegram} save={save} /><Messenger name="bale" title="بله" value={cfg.bale} save={save} /></div>}
      {tab === "sms" && <SmsSettings s={cfg} save={save} />}
      {tab === "options" && <Options s={cfg} users={q.data.users} save={save} />}
    </div>
  );
}
