"use client";
// Customer support portal (SPEC 12.3): SMS-code login, own orders, ticket list/create/reply with photo attachments (jpg/png/webp, 5 MB, max 5).
import { useCallback, useEffect, useState } from "react";
import { pcall } from "@/lib/public";
import { faDigits, toAsciiDigits } from "@/lib/fa";
import { Headset, MessageSquarePlus, ShieldCheck } from "lucide-react";

const IN = "w-full rounded-xl border border-line bg-field px-3 py-2.5 text-sm outline-none focus:border-brand";
const BTN = "rounded-xl bg-accent px-4 py-2.5 text-sm font-bold text-on-accent shadow-sm transition hover:opacity-90 disabled:opacity-50";

function Shell({ children, wide, testid }: { children: React.ReactNode; wide?: boolean; testid: string }) {
  return (
    <div className="min-h-screen bg-gradient-to-b from-brand-soft to-bg px-4 py-8">
      <main data-testid={testid} className={`mx-auto space-y-4 ${wide ? "max-w-2xl" : "max-w-sm"}`}>
        <header className="flex items-center gap-3">
          <span className="grid h-11 w-11 place-items-center rounded-2xl bg-brand text-brand-on shadow"><Headset size={22} /></span>
          <div><h1 className="text-lg font-black">پشتیبانی فرازهنر</h1><p className="text-xs text-hint">پیگیری سفارش، گارانتی و درخواست‌ها</p></div>
        </header>
        <div className="space-y-3 rounded-2xl border border-line bg-card p-5 shadow-sm">{children}</div>
      </main>
    </div>);
}

const TK = "faraz.support.token";
const CATS: Record<string, string> = { damaged: "کالای آسیب‌دیده", wrong_item: "کالای اشتباه", delivery_delay: "تأخیر در ارسال", warranty: "گارانتی", b2b: "سؤال سازمانی", other: "سایر" };

export default function SupportPortal() {
  const [token, setToken] = useState<string | null>(null);
  const [mobile, setMobile] = useState(""); const [code, setCode] = useState(""); const [sent, setSent] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [list, setList] = useState<any[]>([]); const [orders, setOrders] = useState<any[]>([]);
  const [open, setOpen] = useState<any>(null); const [mode, setMode] = useState<"list" | "new">("list");
  const [form, setForm] = useState({ subject: "", body: "", category: "other", related_deal_id: "" }); const [files, setFiles] = useState<File[]>([]);
  const [reply, setReply] = useState("");
  useEffect(() => { try { setToken(localStorage.getItem(TK)); } catch { /* */ } }, []);
  const load = useCallback(async (t: string) => {
    try { setList(await pcall("/support-portal/tickets", { token: t })); setOrders(await pcall("/support-portal/orders", { token: t })); }
    catch (e: any) { if (e.status === 401) { setToken(null); try { localStorage.removeItem(TK); } catch { /* */ } } }
  }, []);
  useEffect(() => { if (token) load(token); }, [token, load]);
  const guard = async (fn: () => Promise<void>) => { setErr(null); try { await fn(); } catch (e: any) { setErr(e.message); } };
  const fd = (o: Record<string, string>) => { const f = new FormData(); Object.entries(o).forEach(([k, v]) => v && f.append(k, v)); files.forEach((x) => f.append("files", x)); return f; };
  const pick = (fl: FileList | null) => {
    const a = Array.from(fl ?? []);
    if (a.length > 5) return setErr("حداکثر ۵ عکس");
    if (a.some((x) => !/^image\/(jpeg|png|webp)$/.test(x.type))) return setErr("فقط عکس jpg، png یا webp");
    if (a.some((x) => x.size > 5 * 1024 * 1024)) return setErr("حجم هر عکس حداکثر ۵ مگابایت");
    setErr(null); setFiles(a);
  };
  if (!token) return (
    <Shell testid="support-login">
      <p className="flex items-center gap-2 text-sm text-hint"><ShieldCheck size={16} className="text-success" /> {sent ? "کد پیامک‌شده را وارد کنید." : "با شماره موبایلی که خرید کرده‌اید وارد شوید."}</p>
      <input className={IN} dir="ltr" inputMode="tel" placeholder="شماره موبایل" value={mobile} onChange={(e) => setMobile(e.target.value)} disabled={sent} />
      {sent && <input className={IN} dir="ltr" inputMode="numeric" placeholder="کد پیامک‌شده" value={code} onChange={(e) => setCode(e.target.value)} />}
      {err && <p role="alert" className="text-sm text-danger">{err}</p>}
      {!sent ? <button className={`w-full ${BTN}`} onClick={() => guard(async () => { await pcall("/support-portal/otp", { json: { mobile: toAsciiDigits(mobile) } }); setSent(true); })}>دریافت کد</button>
        : <button className={`w-full ${BTN}`} onClick={() => guard(async () => { const r = await pcall("/support-portal/login", { json: { mobile: toAsciiDigits(mobile), code: toAsciiDigits(code) } }); try { localStorage.setItem(TK, r.token); } catch { /* */ } setToken(r.token); })}>ورود</button>}
      {sent && <button className="w-full text-xs text-brand" onClick={() => { setSent(false); setCode(""); }}>تغییر شماره</button>}
    </Shell>);
  const openTicket = (id: string) => guard(async () => setOpen(await pcall(`/support-portal/tickets/${id}`, { token })));
  if (open) return (
    <Shell wide testid="support-ticket">
      <button className="text-sm text-brand" onClick={() => { setOpen(null); load(token); }}>← بازگشت</button>
      <div className="flex flex-wrap items-center justify-between gap-2"><h2 className="text-base font-bold">درخواست {faDigits(open.number)}: {open.title}</h2><span className="rounded-full bg-brand-soft px-2.5 py-0.5 text-xs font-bold text-brand">{open.status_label}</span></div>
      <div className="space-y-2">{open.messages.map((m: any) => <div key={m.id} className={`max-w-[85%] rounded-2xl p-3 text-sm ${m.direction === "customer" ? "mr-auto bg-brand-soft" : "ml-auto bg-ov"}`}><b className="text-xs">{m.author}</b><p className="whitespace-pre-wrap">{m.body}</p></div>)}</div>
      {open.status !== "closed" ? <div className="space-y-2">
        <textarea className={IN} rows={3} value={reply} onChange={(e) => setReply(e.target.value)} placeholder="پیام شما…" />
        <input type="file" accept="image/jpeg,image/png,image/webp" multiple onChange={(e) => pick(e.target.files)} />
        {err && <p role="alert" className="text-sm text-danger">{err}</p>}
        <button className={BTN} disabled={!reply.trim()} onClick={() => guard(async () => { await pcall(`/support-portal/tickets/${open.id}/reply`, { form: fd({ body: reply }), token }); setReply(""); setFiles([]); await openTicket(open.id); })}>ارسال پیام</button>
      </div> : <p className="text-sm text-hint">این درخواست بسته شده است؛ برای موضوع جدید درخواست تازه ثبت کنید.</p>}
    </Shell>);
  return (
    <Shell wide testid="support-home">
      <div className="flex items-center justify-between"><h2 className="text-base font-bold">درخواست‌های من <span className="text-hint">({faDigits(list.length)})</span></h2><button className={`${BTN} flex items-center gap-1.5`} onClick={() => setMode(mode === "new" ? "list" : "new")}>{mode === "new" ? "انصراف" : <><MessageSquarePlus size={16} /> درخواست جدید</>}</button></div>
      {mode === "new" && <div className="space-y-2 rounded-xl border border-line bg-ov p-3">
        <input className={IN} placeholder="موضوع" value={form.subject} onChange={(e) => setForm({ ...form, subject: e.target.value })} />
        <select className={IN} value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })}>{Object.entries(CATS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
        <select className={IN} value={form.related_deal_id} onChange={(e) => setForm({ ...form, related_deal_id: e.target.value })}><option value="">سفارش مرتبط (اختیاری)</option>{orders.map((o) => <option key={o.id} value={o.id}>{faDigits(o.number)} — {o.title} ({o.date})</option>)}</select>
        <textarea className={IN} rows={4} placeholder="توضیح مشکل" value={form.body} onChange={(e) => setForm({ ...form, body: e.target.value })} />
        <input type="file" accept="image/jpeg,image/png,image/webp" multiple onChange={(e) => pick(e.target.files)} />
        {err && <p role="alert" className="text-sm text-danger">{err}</p>}
        <button className={BTN} disabled={!form.subject.trim() || !form.body.trim()} onClick={() => guard(async () => { const r = await pcall("/support-portal/tickets", { form: fd(form), token }); setMode("list"); setFiles([]); setForm({ subject: "", body: "", category: "other", related_deal_id: "" }); await load(token); await openTicket(r.id); })}>ثبت درخواست</button>
      </div>}
      <ul className="space-y-2">{list.map((t) => <li key={t.id}><button className="flex w-full items-center justify-between gap-2 rounded-xl border border-line p-3 text-right text-sm transition hover:border-brand hover:bg-brand-soft" onClick={() => openTicket(t.id)}><span className="font-medium">{faDigits(t.number)}: {t.title}</span><span className="shrink-0 text-xs text-hint">{t.status_label}، {t.created}</span></button></li>)}
        {list.length === 0 && <li className="rounded-xl border border-dashed border-line p-6 text-center text-sm text-hint">هنوز درخواستی ندارید.</li>}</ul>
    </Shell>);
}
