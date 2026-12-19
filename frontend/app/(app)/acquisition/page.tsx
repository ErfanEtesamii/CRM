"use client";
// «جذب مشتری»: every way a customer reaches us (web forms, booking links, exhibitions, warranty QR, club, calls, API) in
// one place, with this month's numbers at a glance; each channel has its own tab or settings page.
import { Suspense } from "react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { Bot, CalendarClock, CalendarHeart, ClipboardList, Gift, LayoutGrid, Link2, Magnet, MessageSquare, PhoneIncoming, QrCode, ShieldCheck, Sparkles, Store, type LucideIcon } from "lucide-react";
import { api } from "@/lib/api";
import { faDigits } from "@/lib/fa";
import { Badge, Button, Card, CardSkeleton, ErrorState, Glance, Num } from "@/components/ui";
import { SegTabs } from "@/components/ui/seg-tabs";
import { LinkRow, QrBox } from "@/components/acquisition/shared";
import BookingTab from "@/components/acquisition/booking-tab";
import EventsTab from "@/components/acquisition/events-tab";
import OccasionsTab from "@/components/acquisition/occasions-tab";
import CallsTab from "@/components/acquisition/calls-tab";
import AidaTab from "@/components/acquisition/aida-tab";

const TABS = [
  { key: "overview", label: "کانال‌ها", icon: LayoutGrid },
  { key: "aida", label: "دستیار سایت", icon: Bot },
  { key: "booking", label: "رزرو آنلاین", icon: CalendarClock },
  { key: "events", label: "نمایشگاه", icon: Store },
  { key: "occasions", label: "مناسبت‌ها", icon: CalendarHeart },
  { key: "calls", label: "تماس ورودی", icon: PhoneIncoming },
];

const n = (v: number | undefined) => <Num>{faDigits(v ?? 0)}</Num>;

export default function AcquisitionPage() {
  return <Suspense><Acquisition /></Suspense>;
}

function Acquisition() {
  const sp = useSearchParams(); const router = useRouter(); const path = usePathname();
  const tab = TABS.some((t) => t.key === sp.get("tab")) ? sp.get("tab")! : "overview";
  const go = (k: string) => router.replace(k === "overview" ? path : `${path}?tab=${k}`, { scroll: false });
  const o = useQuery<any>({ queryKey: ["acq-overview"], queryFn: () => api("/acquisition/overview"), refetchInterval: 60_000 });
  const c = o.data?.channels;
  return (
    <div className="space-y-4">
      <Glance title="جذب مشتری" icon={Magnet} description={o.data ? `همه‌ی راه‌های ورود مشتری؛ آمار ${o.data.month}` : "همه‌ی راه‌های ورود مشتری"}
        actions={<>
          <Button variant="outline" onClick={() => go("events")}><QrCode size={16} aria-hidden /> ثبت سرنخ</Button>
          <Button onClick={() => go("booking")}><CalendarClock size={16} aria-hidden /> لینک رزرو من</Button>
        </>}
        groups={c ? [
          { caption: "ورودی این ماه", tiles: [
            { label: "کل", value: n(o.data.total), icon: Sparkles, tone: "brand", zero: !o.data.total },
            { label: "فرم", value: n(c.forms.count), icon: ClipboardList, tone: "info", zero: !c.forms.count, href: "/forms" },
            { label: "گفتگو", value: n(c.chat?.count), hint: c.chat?.leads ? `${faDigits(c.chat.leads)} سرنخ` : undefined, icon: Bot, tone: "warning", zero: !c.chat?.count, onClick: () => go("aida"), selected: tab === "aida" },
            { label: "رزرو", value: n(c.bookings.count), icon: CalendarClock, tone: "success", zero: !c.bookings.count, onClick: () => go("booking"), selected: tab === "booking" },
            { label: "نمایشگاه", value: n(c.capture.count), hint: c.capture.hot ? `${faDigits(c.capture.hot)} داغ` : undefined, icon: Store, tone: "warning", zero: !c.capture.count, onClick: () => go("events"), selected: tab === "events" },
          ] },
          { caption: "دیگر کانال‌ها", tiles: [
            { label: "گارانتی", value: n(c.warranty.count), icon: ShieldCheck, tone: "info", zero: !c.warranty.count, href: "/warranty" },
            { label: "باشگاه", value: n(c.club.count), icon: Gift, tone: "success", zero: !c.club.count, href: "/club-admin" },
            { label: "تماس", value: n(c.calls.count), hint: c.calls.new ? `${faDigits(c.calls.new)} ناشناس` : undefined, icon: PhoneIncoming, tone: "brand", zero: !c.calls.count, onClick: () => go("calls"), selected: tab === "calls" },
          ] },
        ] : []} />
      <SegTabs items={TABS} value={tab} onChange={go} />
      {tab === "overview" && (o.isLoading ? <CardSkeleton n={6} /> : o.isError ? <Card><ErrorState onRetry={() => o.refetch()} /></Card> : <Channels data={o.data} go={go} />)}
      {tab === "aida" && <AidaTab />}
      {tab === "booking" && <BookingTab />}
      {tab === "events" && <EventsTab />}
      {tab === "occasions" && <OccasionsTab />}
      {tab === "calls" && <CallsTab />}
    </div>
  );
}

function Channel({ icon: Icon, title, desc, count, unit = "این ماه", children, action, tone = "bg-brand-soft text-brand" }: {
  icon: LucideIcon; title: string; desc: string; count?: number; unit?: string; children?: React.ReactNode; action?: React.ReactNode; tone?: string;
}) {
  return (
    <section className="flex flex-col gap-3 rounded-2xl border border-line bg-card p-4 shadow-sm transition hover:shadow-lift">
      <div className="flex items-start gap-3">
        <span className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-xl ${tone}`} aria-hidden><Icon size={19} /></span>
        <div className="min-w-0 flex-1">
          <h3 className="font-extrabold">{title}</h3>
          <p className="text-xs leading-5 text-hint">{desc}</p>
        </div>
        {count !== undefined && <div className="text-left leading-tight"><div className="num text-xl font-extrabold">{faDigits(count)}</div><div className="text-[10.5px] text-hint">{unit}</div></div>}
      </div>
      {children && <div className="flex flex-wrap items-center gap-1.5">{children}</div>}
      {action && <div className="mt-auto flex flex-wrap gap-2">{action}</div>}
    </section>
  );
}

function Channels({ data, go }: { data: any; go: (k: string) => void }) {
  const c = data.channels;
  const mine = data.my_booking;
  return (
    <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
      <Channel icon={CalendarClock} title="رزرو آنلاین جلسه" desc="مشتری خودش زمان آزاد شما را انتخاب می‌کند؛ جلسه در تقویم‌تان ثبت می‌شود." count={c.bookings.count} tone="bg-success-soft text-success"
        action={<Button size="sm" variant={mine ? "outline" : "primary"} onClick={() => go("booking")}>{mine ? "تنظیم ساعت‌ها" : "ساخت لینک رزرو"}</Button>}>
        {mine && <div className="flex w-full items-center gap-3"><QrBox text={mine.link} name={`booking-${mine.slug}`} size={72} /><div className="min-w-0 flex-1 space-y-1"><b className="block truncate text-sm">{mine.title}</b><LinkRow url={mine.link} /></div></div>}
      </Channel>
      <Channel icon={Bot} title="دستیار فروش سایت (آیدا)" desc="۲۴ ساعته به بازدیدکننده‌ها جواب می‌دهد و با گرفتن شماره، سرنخ می‌سازد." count={c.chat?.count} tone="bg-warning-soft text-warning"
        action={<Button size="sm" variant="outline" onClick={() => go("aida")}>{c.chat?.enabled ? "گفتگوها" : "راه‌اندازی"}</Button>}>
        <Badge tone={c.chat?.enabled ? "success" : "neutral"} dot>{c.chat?.enabled ? "روشن" : "خاموش"}</Badge>{c.chat?.leads > 0 && <Badge tone="success">{faDigits(c.chat.leads)} سرنخ</Badge>}
      </Channel>
      <Channel icon={Store} title="نمایشگاه و رویداد" desc="ثبت سریع سرنخ در غرفه با موبایل، یا QR که بازدیدکننده خودش اسکن می‌کند." count={c.capture.count} tone="bg-warning-soft text-warning"
        action={<Button size="sm" onClick={() => go("events")}>رویدادها</Button>}>
        <div className="flex flex-wrap gap-1.5"><Badge tone="danger" dot>{faDigits(c.capture.hot)} داغ</Badge><Badge tone="neutral">{faDigits(c.capture.events)} رویداد فعال</Badge></div>
      </Channel>
      <Channel icon={ClipboardList} title="فرم‌های وب‌سایت" desc="فرم «تماس با ما» یا درخواست کاتالوگ روی سایت؛ هر ثبت یک کارت سرنخ می‌سازد." count={c.forms.count} tone="bg-info-soft text-info"
        action={<Link href="/forms"><Button size="sm" variant="outline">مدیریت فرم‌ها</Button></Link>}>
        <Badge tone="neutral">{faDigits(c.forms.active)} فرم فعال</Badge>
      </Channel>
      <Channel icon={PhoneIncoming} title="تماس ورودی (کالر آی‌دی)" desc="هنگام زنگ خوردن، پرونده‌ی تماس‌گیرنده روی صفحه باز می‌شود." count={c.calls.count} tone="bg-brand-soft text-brand"
        action={<Button size="sm" variant="outline" onClick={() => go("calls")}>{c.calls.enabled ? "تماس‌ها" : "راه‌اندازی"}</Button>}>
        <Badge tone={c.calls.enabled ? "success" : "neutral"} dot>{c.calls.enabled ? "روشن" : "خاموش"}</Badge>
      </Channel>
      <Channel icon={ShieldCheck} title="فعال‌سازی گارانتی با QR" desc="QR روی محصول؛ مشتری با اسکن، گارانتی را فعال و شماره‌اش ثبت می‌شود." count={c.warranty.count} tone="bg-teal-soft text-teal"
        action={<Link href="/warranty"><Button size="sm" variant="outline">سریال‌ها</Button></Link>} />
      <Channel icon={Gift} title="باشگاه مشتریان" desc="عضویت با موبایل و کد، امتیاز خرید و کد تخفیف؛ عضو جدید = مخاطب جدید." count={c.club.count} tone="bg-purple-soft text-purple"
        action={<Link href="/club-admin"><Button size="sm" variant="outline">باشگاه</Button></Link>} />
      <Channel icon={MessageSquare} title="پیامک ورودی" desc="فرستنده‌ی ناشناس با قانون پیامک ورودی به اشخاص و گروه اضافه می‌شود." tone="bg-success-soft text-success"
        action={<Link href="/settings/sms"><Button size="sm" variant="outline">قوانین ورودی</Button></Link>} />
      <Channel icon={Link2} title="API، ووکامرس و اتصال‌ها" desc="ووکامرس، بازارها، گرویتی فرم، پرس‌لاین و n8n با وبهوک و API سرنخ می‌سازند." tone="bg-info-soft text-info"
        action={<><Link href="/settings/sync"><Button size="sm" variant="outline">فروشگاه‌ها</Button></Link><Link href="/settings/api"><Button size="sm" variant="ghost">API و وبهوک</Button></Link></>} />
      <Channel icon={CalendarHeart} title="مناسبت‌های سازمانی" desc="پیش از نوروز، یلدا و روز کارمند، برای هر مشتری سازمانی پیگیری ساخته می‌شود." tone="bg-danger-soft text-danger"
        action={<Button size="sm" variant="outline" onClick={() => go("occasions")}>مناسبت‌ها</Button>} />
    </div>
  );
}
