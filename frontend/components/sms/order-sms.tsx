"use client";
// The Order Sync bot's «پنل پیامکی», inside the CRM: the same queue and the same actions, run by the engine.
import { useState } from "react";
import Link from "next/link";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCheck, Clock3, FlaskConical, ListX, Pencil, RotateCcw, Send, Smartphone, TriangleAlert, XCircle } from "lucide-react";
import { api } from "@/lib/api";
import { faDigits } from "@/lib/fa";
import { Badge, Button, Card, Empty, Input, ListSkeleton, Modal, SearchInput, cn, useToast } from "@/components/ui";
import { Stat, Text } from "@/components/order-automation/shared";

const PAGE = 20;

export default function OrderSms() {
  const toast = useToast();
  const qc = useQueryClient();
  const q = useQuery<any>({ queryKey: ["ordersync-sms"], queryFn: () => api("/ordersync/sms"), refetchInterval: 3000 });
  const [busy, setBusy] = useState("");
  const [dialog, setDialog] = useState<"" | "start" | "demo">("");
  const [edit, setEdit] = useState<any>(null);
  const [ip, setIp] = useState("");
  const [demo, setDemo] = useState({ phone: "", name: "" });
  const [find, setFind] = useState("");
  const [page, setPage] = useState(0);
  const [reviewOnly, setReviewOnly] = useState(false);
  if (q.error) return <Empty title="پنل پیامک سفارش‌ها در دسترس نیست" hint={(q.error as Error).message} />;
  if (!q.data) return <ListSkeleton rows={6} />;
  const { live, configured, hidden, state: s } = q.data;
  const on = (button: string) => !hidden.includes(button);

  async function send(action: string, body: object = {}) {
    setBusy(action);
    try {
      const r = await api(`/ordersync/sms/${action}`, { method: "POST", json: body });
      toast.success(r.message);
      await qc.invalidateQueries({ queryKey: ["ordersync-sms"] });
      return true;
    } catch (e) { toast.error((e as Error).message); return false; } finally { setBusy(""); }
  }

  const setup = <p className="text-sm text-hint">گوشی را در <Link className="text-brand" href="/api-panel">پنل API</Link> وصل کنید و «پیامک ۱» را در <Link className="text-brand" href="/order-automation?tab=sms">اتوماسیون سفارشات</Link> روشن کنید.</p>;
  if (!s) return <Card><Empty icon={<Smartphone size={22} />} title="هنوز اطلاعاتی از موتور سفارش‌ها نیامده" hint="اتوماسیون سفارشات را شروع کنید." />{setup}</Card>;
  const c = s.counts;
  const running = s.batch?.state === "running";
  const rows = s.queue.filter((r: any) => (!reviewOnly || r.review) && (!find || `${r.name} ${r.phone} ${r.order_id} ${r.original}`.toLowerCase().includes(find.toLowerCase())));
  const pages = Math.max(1, Math.ceil(rows.length / PAGE));
  const current = Math.min(page, pages - 1);
  const ready = Math.max(0, c.pending - c.review);
  const canSend = live && s.enabled && !s.dry_run;

  return (
    <div className="space-y-4">
      {!live && <div role="alert" className="flex items-center gap-2 rounded-2xl bg-warning-soft p-3 text-sm text-warning"><TriangleAlert size={18} aria-hidden /> موتور سفارش‌ها متوقف است؛ آنچه می‌بینید آخرین وضعیت است و دکمه‌ها کار نمی‌کنند.</div>}
      {(!configured || !s.enabled) && <div className="rounded-2xl bg-warning-soft p-3 text-warning"><p className="text-sm font-bold">ارسال پیامک مشتری غیرفعال است.</p>{setup}</div>}
      {s.dry_run && <div className="rounded-2xl bg-warning-soft p-3 text-sm text-warning">حالت آزمایشی روشن است؛ چیزی واقعاً ارسال نمی‌شود.</div>}

      {on("status") && <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-5">
        <Stat icon={Clock3} label="در صف" value={faDigits(c.pending)} hint={c.stale ? `${faDigits(c.stale)} قدیمی و ردشدنی` : undefined} tone="accent" />
        <Stat icon={CheckCheck} label="منتظر تأیید اسم" value={faDigits(c.review)} tone="info" onClick={() => { setReviewOnly(true); setPage(0); }} />
        <Stat icon={Send} label="ارسال‌شده در ۲۴ ساعت" value={faDigits(c.sent24)} tone="success" />
        <Stat icon={RotateCcw} label="تأییدنشده توسط گوشی" value={faDigits(c.unconfirmed)} />
        <Stat icon={XCircle} label="ناموفق" value={faDigits(c.failed)} tone="danger" hint={`${faDigits(c.skipped)} ردشده`} />
      </div>}

      {s.batch && <Card title={running ? "ارسال در حال انجام" : "درخواست منتظر"}>
        {running ? <>
          <div className="h-3 overflow-hidden rounded-full bg-ov8"><div className="h-full rounded-full bg-gradient-to-l from-accent to-teal transition-all" style={{ width: `${s.batch.total ? (s.batch.done / s.batch.total) * 100 : 0}%` }} /></div>
          <p className="mt-2 text-sm text-hint">{faDigits(s.batch.done)} از {faDigits(s.batch.total)} به گوشی داده شد</p>
        </> : <div className="flex items-center justify-between gap-3"><p className="text-sm">{s.batch.state === "awaiting_ip" ? "ربات منتظر آی‌پی گوشی است." : "ربات منتظر تأیید شروع است."}</p>{on("send") && <Button variant="outline" onClick={() => send("cancel")}>لغو درخواست</Button>}</div>}
      </Card>}

      <div className="flex flex-wrap gap-2">
        {on("send") && <Button disabled={!canSend || running || ready === 0 || s.mode !== "manual"} onClick={() => setDialog("start")}><Send size={16} aria-hidden /> ارسال پیامک اول ({faDigits(ready)})</Button>}
        {on("demo") && <Button variant="outline" disabled={!canSend || running} onClick={() => setDialog("demo")}><FlaskConical size={16} aria-hidden /> دموی پیامک</Button>}
        {on("test") && <Button variant="outline" disabled={!canSend || running} loading={busy === "test"} onClick={() => send("test")}><Smartphone size={16} aria-hidden /> ارسال تست</Button>}
        {on("retry") && <Button variant="outline" disabled={!live || running || c.unconfirmed === 0} onClick={() => confirm(`اول در گوشی مطمئن شوید این ${faDigits(c.unconfirmed)} پیام ارسال نشده‌اند، وگرنه مشتری دو پیامک می‌گیرد. به صف برگردند؟`) && send("retry")}><RotateCcw size={16} aria-hidden /> ارسال مجدد تأییدنشده‌ها</Button>}
        {on("clear") && <Button variant="ghost" disabled={!live || running || c.pending === 0} onClick={() => confirm(`${faDigits(c.pending)} پیام از صف حذف شود؟ هیچ‌کدام برای مشتری ارسال نمی‌شود.`) && send("clear")}><ListX size={16} aria-hidden /> خالی کردن صف</Button>}
      </div>
      {s.mode !== "manual" && <p className="text-sm text-hint">حالت «خودکار» است: پیام‌ها سر وقتشان خودشان ارسال می‌شوند.</p>}

      <Card title="صف پیامک" className="space-y-3">
        <div className="flex flex-wrap items-center gap-2">
          <SearchInput className="min-w-[12rem] flex-1" aria-label="جستجو در صف" placeholder="نام، شماره یا سفارش" value={find} onChange={(e) => { setFind(e.target.value); setPage(0); }} onClear={() => setFind("")} />
          {on("names") && <>
            <button aria-pressed={reviewOnly} onClick={() => { setReviewOnly(!reviewOnly); setPage(0); }} className={cn("min-h-9 rounded-full px-4 text-sm", reviewOnly ? "bg-accent font-bold text-on-accent" : "bg-ov text-hint")}>فقط منتظر تأیید</button>
            {c.review > 0 && <Button variant="secondary" disabled={!live} loading={busy === "approve"} onClick={() => confirm("همه‌ی اسم‌ها تأیید شوند؟") && send("approve", { all: true })}>تأیید همه‌ی اسم‌ها</Button>}
          </>}
        </div>
        {rows.length === 0 ? <Empty title="پیامی در این فهرست نیست" /> : <ul className="space-y-2">{rows.slice(current * PAGE, (current + 1) * PAGE).map((r: any) => (
          <li key={r.rowid} className={cn("flex flex-wrap items-center gap-3 rounded-xl border border-line p-3", r.review && "border-r-4 border-r-warning")}>
            <div className="min-w-0 flex-1">
              <p className="font-bold">{r.name || "بدون اسم"} {r.original && <span className="text-xs font-normal text-hint">(مشتری نوشته: {r.original})</span>}</p>
              <p className="flex flex-wrap gap-x-3 text-xs text-hint"><span dir="ltr">{r.phone.replace(/^\+98/, "0")}</span><span dir="ltr">{r.platform} {r.order_id}</span></p>
            </div>
            {r.review && <Badge tone="warning">منتظر تأیید</Badge>}
            {r.review && on("names") && <Button size="sm" disabled={!live} onClick={() => send("approve", { rowid: r.rowid })}>تأیید</Button>}
            {on("edit") && <Button size="sm" variant="outline" disabled={!live} onClick={() => setEdit({ ...r, newName: r.name, newPhone: r.phone.replace(/^\+98/, "0") })}><Pencil size={14} aria-hidden /> ویرایش</Button>}
          </li>
        ))}</ul>}
        {pages > 1 && <div className="flex items-center justify-center gap-3"><Button variant="outline" size="sm" disabled={current === 0} onClick={() => setPage(current - 1)}>قبلی</Button><span className="text-sm text-hint">صفحه‌ی {faDigits(current + 1)} از {faDigits(pages)}</span><Button variant="outline" size="sm" disabled={current >= pages - 1} onClick={() => setPage(current + 1)}>بعدی</Button></div>}
      </Card>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="متن پیامک اول"><p className="whitespace-pre-wrap rounded-xl bg-brand-soft p-3 text-sm leading-7">{s.sample}</p><p className="mt-2 text-xs text-hint">نمونه با اسم «جواد». <Link className="text-brand" href="/order-automation?tab=sms">تغییر متن</Link></p></Card>
        <Card title="نتیجه‌ی آخرین کارها">
          {s.results.length === 0 ? <p className="text-sm text-hint">هنوز کاری انجام نشده است.</p> : <ul className="max-h-48 space-y-1 overflow-auto text-sm">{[...s.results].reverse().map((r: any, i: number) => <li key={i} className={r.ok ? "" : "text-danger"}>{r.message}</li>)}</ul>}
        </Card>
      </div>
      {s.unconfirmed.length > 0 && <Card title="تأییدنشده توسط گوشی"><ul className="space-y-1 text-sm">{s.unconfirmed.map((u: any) => <li key={`${u.platform}-${u.order_id}`} dir="ltr" className="text-right">{u.platform} {u.order_id}: {u.phone}</li>)}</ul></Card>}

      <Modal open={dialog === "start"} onClose={() => setDialog("")} title="ارسال پیامک اول">
        <div className="space-y-3 text-sm">
          <p><b>{faDigits(ready)}</b> پیامک آماده است و به ترتیب ثبت سفارش، یکی‌یکی از گوشی ارسال می‌شود. سفارش‌های لغو یا ارسال‌شده خودکار رد می‌شوند.</p>
          {s.quiet && <p className="rounded-xl bg-warning-soft p-3 text-warning">الان ساعت سکوت ({s.quiet_label}) است؛ مشتری‌ها شب پیامک می‌گیرند.</p>}
          {s.route_mode === "ask" && <Text label="آی‌پی گوشی در شبکه" value={ip} placeholder={s.last_ip || "192.168.1.43"} onChange={setIp} />}
          <div className="flex flex-wrap gap-2">
            <Button loading={busy === "start"} onClick={async () => { if (await send("start", { ip, override_quiet: s.quiet })) setDialog(""); }}>{s.quiet ? "با این حال شروع کن" : "شروع ارسال"}</Button>
            {s.route_mode === "ask" && <Button variant="outline" onClick={async () => { if (await send("start", { cloud: true, override_quiet: s.quiet })) setDialog(""); }}>فقط ابری</Button>}
            <Button variant="ghost" onClick={() => setDialog("")}>انصراف</Button>
          </div>
        </div>
      </Modal>
      <Modal open={dialog === "demo"} onClose={() => setDialog("")} title="دموی پیامک اول">
        <form className="space-y-3" onSubmit={async (e) => { e.preventDefault(); if (await send("demo", demo)) setDialog(""); }}>
          <p className="text-sm text-hint">همان متنی که مشتری می‌گیرد، به شماره‌ی دلخواه شما ارسال می‌شود (بیرون از صف).</p>
          <Text label="شماره‌ی موبایل" value={demo.phone} placeholder={s.test_phone || "09121234567"} onChange={(phone) => setDemo({ ...demo, phone })} />
          <Text rtl label="اسم (اختیاری)" value={demo.name} onChange={(name) => setDemo({ ...demo, name })} />
          <Button type="submit" loading={busy === "demo"} disabled={!demo.phone.trim()}>ارسال دمو</Button>
        </form>
      </Modal>
      <Modal open={!!edit} onClose={() => setEdit(null)} title="ویرایش گیرنده">
        {edit && <form className="space-y-3" onSubmit={async (e) => {
          e.preventDefault();
          if (await send("edit", { rowid: edit.rowid, name: edit.newName === edit.name ? "" : edit.newName, phone: edit.newPhone })) setEdit(null);
        }}>
          <label className="block text-sm"><span className="mb-1 block font-medium text-hint">اسم و فامیل</span><Input className="w-full" value={edit.newName} onChange={(e) => setEdit({ ...edit, newName: e.target.value })} /></label>
          <Text label="موبایل" value={edit.newPhone} onChange={(newPhone) => setEdit({ ...edit, newPhone })} />
          <Button type="submit" loading={busy === "edit"}>ذخیره</Button>
        </form>}
      </Modal>
    </div>
  );
}
