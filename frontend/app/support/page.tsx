"use client";
// Customer support portal (SPEC 12.3): SMS-code login, own orders, ticket list/create/reply with photo attachments (jpg/png/webp, 5 MB, max 5).
import { useCallback, useEffect, useState } from "react";
import { pcall } from "@/lib/public";
import { faDigits, toAsciiDigits } from "@/lib/fa";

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
    <main className="mx-auto max-w-sm space-y-3 p-6" data-testid="support-login">
      <h1 className="text-xl font-bold">پشتیبانی فرازهنر</h1>
      <input className="w-full rounded-lg border p-2 text-sm" dir="ltr" inputMode="tel" placeholder="شماره موبایل" value={mobile} onChange={(e) => setMobile(e.target.value)} disabled={sent} />
      {sent && <input className="w-full rounded-lg border p-2 text-sm" dir="ltr" inputMode="numeric" placeholder="کد پیامک‌شده" value={code} onChange={(e) => setCode(e.target.value)} />}
      {err && <p role="alert" className="text-sm text-red-600">{err}</p>}
      {!sent ? <button className="w-full rounded-lg bg-brand p-2 text-white" onClick={() => guard(async () => { await pcall("/support-portal/otp", { json: { mobile: toAsciiDigits(mobile) } }); setSent(true); })}>دریافت کد</button>
        : <button className="w-full rounded-lg bg-brand p-2 text-white" onClick={() => guard(async () => { const r = await pcall("/support-portal/login", { json: { mobile: toAsciiDigits(mobile), code: toAsciiDigits(code) } }); try { localStorage.setItem(TK, r.token); } catch { /* */ } setToken(r.token); })}>ورود</button>}
    </main>);
  const openTicket = (id: string) => guard(async () => setOpen(await pcall(`/support-portal/tickets/${id}`, { token })));
  if (open) return (
    <main className="mx-auto max-w-xl space-y-3 p-4" data-testid="support-ticket">
      <button className="text-sm text-brand" onClick={() => { setOpen(null); load(token); }}>← بازگشت</button>
      <h1 className="text-lg font-bold">درخواست {faDigits(open.number)} — {open.title}</h1><p className="text-xs text-stone-500">وضعیت: {open.status_label}</p>
      <div className="space-y-2">{open.messages.map((m: any) => <div key={m.id} className={`rounded-xl p-3 text-sm ${m.direction === "customer" ? "bg-brand-soft" : "bg-stone-100"}`}><b className="text-xs">{m.author}</b><p className="whitespace-pre-wrap">{m.body}</p></div>)}</div>
      {open.status !== "closed" ? <div className="space-y-2">
        <textarea className="w-full rounded-lg border p-2 text-sm" rows={3} value={reply} onChange={(e) => setReply(e.target.value)} placeholder="پیام شما…" />
        <input type="file" accept="image/jpeg,image/png,image/webp" multiple onChange={(e) => pick(e.target.files)} />
        {err && <p role="alert" className="text-sm text-red-600">{err}</p>}
        <button className="rounded-lg bg-brand px-4 py-2 text-white" onClick={() => guard(async () => { await pcall(`/support-portal/tickets/${open.id}/reply`, { form: fd({ body: reply }), token }); setReply(""); setFiles([]); await openTicket(open.id); })}>ارسال پیام</button>
      </div> : <p className="text-sm text-stone-500">این درخواست بسته شده است؛ برای موضوع جدید درخواست تازه ثبت کنید.</p>}
    </main>);
  return (
    <main className="mx-auto max-w-xl space-y-4 p-4" data-testid="support-home">
      <div className="flex items-center justify-between"><h1 className="text-xl font-bold">درخواست‌های من</h1><button className="rounded-lg bg-brand px-3 py-2 text-sm text-white" onClick={() => setMode(mode === "new" ? "list" : "new")}>{mode === "new" ? "انصراف" : "درخواست جدید"}</button></div>
      {mode === "new" && <div className="space-y-2 rounded-xl border p-3">
        <input className="w-full rounded-lg border p-2 text-sm" placeholder="موضوع" value={form.subject} onChange={(e) => setForm({ ...form, subject: e.target.value })} />
        <select className="w-full rounded-lg border p-2 text-sm" value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })}>{Object.entries(CATS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
        <select className="w-full rounded-lg border p-2 text-sm" value={form.related_deal_id} onChange={(e) => setForm({ ...form, related_deal_id: e.target.value })}><option value="">سفارش مرتبط (اختیاری)</option>{orders.map((o) => <option key={o.id} value={o.id}>{faDigits(o.number)} — {o.title} ({o.date})</option>)}</select>
        <textarea className="w-full rounded-lg border p-2 text-sm" rows={4} placeholder="توضیح مشکل" value={form.body} onChange={(e) => setForm({ ...form, body: e.target.value })} />
        <input type="file" accept="image/jpeg,image/png,image/webp" multiple onChange={(e) => pick(e.target.files)} />
        {err && <p role="alert" className="text-sm text-red-600">{err}</p>}
        <button className="rounded-lg bg-brand px-4 py-2 text-white" onClick={() => guard(async () => { const r = await pcall("/support-portal/tickets", { form: fd(form), token }); setMode("list"); setFiles([]); setForm({ subject: "", body: "", category: "other", related_deal_id: "" }); await load(token); await openTicket(r.id); })}>ثبت درخواست</button>
      </div>}
      <ul className="space-y-2">{list.map((t) => <li key={t.id}><button className="flex w-full justify-between rounded-xl border p-3 text-right text-sm" onClick={() => openTicket(t.id)}><span>{faDigits(t.number)} — {t.title}</span><span className="text-xs text-stone-500">{t.status_label} · {t.created}</span></button></li>)}
        {list.length === 0 && <li className="text-sm text-stone-500">هنوز درخواستی ندارید.</li>}</ul>
    </main>);
}
