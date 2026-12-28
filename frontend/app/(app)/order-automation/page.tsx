"use client";
// Order automation: the embedded Order Sync engine — dashboard, orders, follow-ups, sources, options. Bots live in «اتصال‌ها» and SMS in «پیامک».
import { useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Activity, Bot, KeyRound, LayoutDashboard, ListChecks, MessageSquare, Play, PlugZap, RotateCw, ShoppingBag, SlidersHorizontal, Square, Wand2 } from "lucide-react";
import { api } from "@/lib/api";
import { ago } from "@/lib/jalali";
import { Button, Empty, ListSkeleton, cn, useToast } from "@/components/ui";
import { SegTabs } from "@/components/ui/seg-tabs";
import Todo from "@/components/order-automation/todo";
import Dashboard from "@/components/order-automation/dashboard";
import Orders from "@/components/order-automation/orders";
import Followups from "@/components/order-automation/followups";
import Sources from "@/components/order-automation/sources";
import { useOrderSettings } from "@/components/order-automation/use-settings";
import Options from "@/components/order-automation/options";
import Customize from "@/components/order-automation/customize";

const TABS = [
  { key: "dashboard", label: "امروز", icon: LayoutDashboard }, { key: "orders", label: "سفارش‌ها", icon: ShoppingBag },
  { key: "followups", label: "پیگیری امروز", icon: ListChecks }, { key: "sources", label: "منبع‌ها و گزارش", icon: PlugZap },
  { key: "options", label: "تنظیمات", icon: SlidersHorizontal }, { key: "customize", label: "شخصی‌سازی", icon: Wand2 },
];

function Hero({ s, control }: { s: any; control: (a: "start" | "stop" | "restart") => void }) {
  const state = !s ? "…" : s.running ? "در حال اجرا" : s.enabled ? "در انتظار اجرا" : "متوقف";
  const dot = s?.running ? "bg-success-solid" : s?.enabled ? "bg-accent" : "bg-danger-solid";
  return (
    <header className="relative overflow-hidden rounded-3xl bg-rail p-5 text-rail-fg shadow-lg sm:p-7">
      <span aria-hidden className="pointer-events-none absolute -left-16 -top-24 h-64 w-64 rounded-full bg-accent opacity-20 blur-3xl" />
      <span aria-hidden className="pointer-events-none absolute -bottom-28 right-1/3 h-64 w-64 rounded-full bg-teal opacity-25 blur-3xl" />
      <div className="relative flex flex-wrap items-center justify-between gap-4">
        <div className="min-w-0">
          <h1 className="flex items-center gap-3 text-2xl font-black sm:text-3xl"><span className="flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl bg-accent text-on-accent shadow-md"><Activity size={24} aria-hidden /></span>اتوماسیون سفارشات</h1>
          <p className="mt-2 max-w-xl text-sm opacity-80">سفارش فروشگاه‌ها را می‌گیرد، در کاریز «سفارشات» ثبت می‌کند و خبرش را به تلگرام و بله می‌فرستد.</p>
          <p className="mt-3 inline-flex items-center gap-2 rounded-full bg-rail-on px-3 py-1.5 text-sm font-bold">
            <span aria-hidden className="relative flex h-2.5 w-2.5">{s?.running && <span className={cn("absolute h-full w-full animate-ping rounded-full opacity-75", dot)} />}<span className={cn("relative h-2.5 w-2.5 rounded-full", dot)} /></span>
            {state}{s?.heartbeat_at && <span className="font-normal opacity-75">، آخرین خبر {ago(s.heartbeat_at)}</span>}
          </p>
        </div>
        {s && <div className="flex flex-wrap gap-2">
          {s.enabled ? <>
            <Button variant="danger" onClick={() => control("stop")}><Square size={16} aria-hidden /> توقف</Button>
            <Button variant="outline" className="!bg-card !text-text" onClick={() => control("restart")}><RotateCw size={16} aria-hidden /> راه‌اندازی دوباره</Button>
          </> : <Button onClick={() => control("start")}><Play size={16} aria-hidden /> شروع</Button>}
        </div>}
      </div>
    </header>
  );
}

// what used to be a tab here and now has its own panel
const MOVED: Record<string, string> = { bots: "/order-bots", sms: "/sms/rules" };
const RELATED = [
  { href: "/api-panel", label: "کلیدهای فروشگاه‌ها", icon: KeyRound }, { href: "/order-bots", label: "ربات سفارش‌ها", icon: Bot },
  { href: "/sms/orders", label: "ارسال پیامک سفارش‌ها", icon: MessageSquare },
];

export default function OrderAutomation() {
  const qc = useQueryClient();
  const toast = useToast();
  const router = useRouter();
  const [tab, setTab] = useState("dashboard");
  const [stage, setStage] = useState("");
  const [report, setReport] = useState(false);
  useEffect(() => {
    const t = new URLSearchParams(window.location.search).get("tab");
    if (t && MOVED[t]) router.replace(MOVED[t]); else if (t && TABS.some((x) => x.key === t)) setTab(t);
  }, [router]);
  const { query: q, save } = useOrderSettings();
  const st = useQuery<any>({ queryKey: ["ordersync-status"], queryFn: () => api("/ordersync/status"), refetchInterval: 5000, enabled: !!q.data });
  const s = st.data;
  const open = (key: string, stageId = "") => { setStage(stageId); setTab(key); window.history.replaceState(null, "", `?tab=${key}`); };
  async function control(action: "start" | "stop" | "restart") {
    try { await api(`/ordersync/${action}`, { method: "POST" }); await qc.invalidateQueries({ queryKey: ["ordersync-status"] }); }
    catch (e) { toast.error((e as Error).message); }
  }
  if (q.error) return <Empty title="دسترسی ندارید" hint={(q.error as Error).message} />;
  const cfg = q.data?.settings;
  const tabs = TABS.filter((t) => t.key === "customize" || !cfg?.ui.hidden_tabs.includes(t.key));
  const shown = tabs.some((t) => t.key === tab) ? tab : tabs[0].key;
  return (
    <div className="max-w-7xl space-y-4">
      <Hero s={s} control={control} />
      {s?.enabled && !s.runner_alive && <div role="alert" className="rounded-2xl bg-warning-soft p-3 text-sm text-warning">سرویس اجراکننده‌ی سفارش‌ها در دسترس نیست. آن را روی سرور اجرا کنید (<span dir="ltr">CrmOrderSync</span> در ویندوز، کانتینر <span dir="ltr">ordersync</span> در Docker).</div>}
      {s?.warnings.length > 0 && <div className="rounded-2xl bg-warning-soft p-3"><p className="text-sm font-bold text-warning">موارد نیازمند توجه</p><ul className="mt-1 list-disc pr-5 text-sm text-warning">{s.warnings.map((w: string) => <li key={w}>{w}</li>)}</ul></div>}
      <div className="max-sm:[&>div]:flex-nowrap max-sm:[&>div]:overflow-x-auto max-sm:[&_button]:shrink-0">
        <SegTabs value={shown} onChange={(k) => open(k)} items={tabs} />
      </div>
      {!cfg ? <ListSkeleton rows={6} /> : <div key={shown} className="animate-rise">
        {shown === "dashboard" && (
          <div className="space-y-6">
            <Todo onOpen={open} />
            <section className="space-y-3">
              <Button variant="outline" aria-expanded={report} onClick={() => setReport(!report)}><LayoutDashboard size={16} aria-hidden /> {report ? "بستن گزارش فروش" : "دیدن گزارش فروش"}</Button>
              {report && <Dashboard onOpen={open} ui={cfg.ui} />}
            </section>
          </div>
        )}
        {shown === "orders" && <Orders initialStage={stage} ui={cfg.ui} />}
        {shown === "followups" && <Followups />}
        {shown === "sources" && <Sources status={s} />}
        {shown === "options" && <Options s={cfg} users={q.data.users} save={save} />}
        {shown === "customize" && <Customize s={cfg} tabs={TABS.filter((t) => t.key !== "customize").map((t): [string, string] => [t.key, t.label])} save={save} />}
      </div>}
      <nav aria-label="پنل‌های مرتبط" className="flex flex-wrap items-center gap-2 border-t border-line pt-4 text-sm">
        <span className="text-hint">تنظیمات مرتبط:</span>
        {RELATED.map((r) => <Link key={r.href} href={r.href} className="flex min-h-10 items-center gap-2 rounded-xl bg-ov px-3 text-brand transition hover:bg-brand-soft"><r.icon size={15} aria-hidden />{r.label}</Link>)}
      </nav>
    </div>
  );
}
