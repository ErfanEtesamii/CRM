"use client";
// Website chat with the sales assistant (Didar «آیدا»): opens full-page from a link, or inside the floating widget iframe.
import { Suspense, useEffect, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import { Bot, SendHorizonal, UserRound } from "lucide-react";
import { pcall } from "@/lib/public";
import { toAsciiDigits } from "@/lib/fa";
import { cn } from "@/components/ui";

type Msg = { role: "bot" | "visitor"; text: string };

export default function ChatPage() { return <Suspense><Chat /></Suspense>; }

function Chat() {
  const sp = useSearchParams();
  const embed = sp.get("embed") === "1";
  const [cfg, setCfg] = useState<any>(null);
  const [token, setToken] = useState<string | null>(null);
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [ask, setAsk] = useState(false);
  const [lead, setLead] = useState(false);
  const [c, setC] = useState({ name: "", mobile: "" });
  const [err, setErr] = useState<string | null>(null);
  const end = useRef<HTMLDivElement>(null);
  useEffect(() => { pcall("/acquisition-public/chat/config").then(setCfg).catch(() => setCfg({ enabled: false })); }, []);
  useEffect(() => { end.current?.scrollIntoView({ behavior: "smooth" }); }, [msgs, busy, ask]);
  useEffect(() => {
    if (!cfg?.enabled || token) return;
    pcall("/acquisition-public/chat/start", { json: { page_url: sp.get("from") || document.referrer || null } })
      .then((r) => { setToken(r.token); setMsgs([{ role: "bot", text: r.greeting }]); }).catch((e) => setErr(e.message));
  }, [cfg, token, sp]);

  const send = async (e?: React.FormEvent) => {
    e?.preventDefault();
    const t = text.trim(); if (!t || !token || busy) return;
    setText(""); setMsgs((m) => [...m, { role: "visitor", text: t }]); setBusy(true); setErr(null);
    try { const r = await pcall(`/acquisition-public/chat/${token}/message`, { json: { text: t } }); setMsgs((m) => [...m, { role: "bot", text: r.reply }]); setAsk(r.ask_contact); setLead(r.lead); }
    catch (ex: any) { setErr(ex.message); } finally { setBusy(false); }
  };
  const contact = async (e: React.FormEvent) => {
    e.preventDefault(); if (!token) return; setBusy(true); setErr(null);
    try { const r = await pcall(`/acquisition-public/chat/${token}/contact`, { json: { name: c.name, mobile: toAsciiDigits(c.mobile) } }); setMsgs((m) => [...m, { role: "bot", text: r.reply }]); setAsk(false); setLead(true); }
    catch (ex: any) { setErr(ex.message); } finally { setBusy(false); }
  };

  if (cfg && !cfg.enabled) return <main className="flex min-h-screen items-center justify-center p-6 text-sm text-hint">گفتگوی آنلاین در دسترس نیست.</main>;
  const color = cfg?.color ?? "var(--accent)";
  return (
    <main className={cn("flex flex-col bg-card", embed ? "h-screen" : "mx-auto my-6 h-[min(720px,calc(100vh-3rem))] max-w-md overflow-hidden rounded-3xl border border-line shadow-lg")} data-testid="public-chat">
      <header className="flex items-center gap-3 px-4 py-3 text-brand-on" style={{ background: color }}>
        <span className="flex h-10 w-10 items-center justify-center rounded-full"  style={{ background: "rgba(255,255,255,.25)" }}><Bot size={20} aria-hidden /></span>
        <div className="leading-tight"><div className="font-extrabold">{cfg?.name ?? "…"}</div><div className="text-xs opacity-90">{cfg?.company} <span className="mx-1">|</span> پاسخ‌گوی آنلاین</div></div>
      </header>
      <div className="flex-1 space-y-2 overflow-y-auto bg-ov p-3">
        {msgs.map((m, i) => (
          <div key={i} className={cn("flex items-end gap-2", m.role === "visitor" ? "flex-row-reverse" : "")}>
            <span className={cn("flex h-7 w-7 shrink-0 items-center justify-center rounded-full", m.role === "bot" ? "bg-card text-hint" : "bg-brand text-brand-on")}>{m.role === "bot" ? <Bot size={14} /> : <UserRound size={14} />}</span>
            <p className={cn("max-w-[80%] whitespace-pre-wrap rounded-2xl px-3 py-2 text-sm leading-7 shadow-sm", m.role === "bot" ? "rounded-br-sm bg-card" : "rounded-bl-sm bg-brand text-brand-on")}>{m.text}</p>
          </div>
        ))}
        {busy && <div className="flex gap-1 px-10" aria-label="در حال نوشتن">{[0, 1, 2].map((i) => <span key={i} className="h-2 w-2 animate-bounce rounded-full bg-hint" style={{ animationDelay: `${i * 120}ms` }} />)}</div>}
        {ask && !lead && (
          <form onSubmit={contact} className="mx-auto max-w-[90%] space-y-2 rounded-2xl border border-line bg-card p-3 shadow-sm">
            <input required aria-label="نام" placeholder="نام و نام خانوادگی" value={c.name} onChange={(e) => setC({ ...c, name: e.target.value })} className="w-full rounded-xl bg-field p-2.5 text-sm" />
            <input required aria-label="موبایل" placeholder="موبایل ۰۹۱۲…" dir="ltr" inputMode="tel" value={c.mobile} onChange={(e) => setC({ ...c, mobile: e.target.value })} className="w-full rounded-xl bg-field p-2.5 text-center text-sm" />
            <button disabled={busy} className="w-full rounded-xl py-2.5 text-sm font-bold text-brand-on disabled:opacity-60" style={{ background: color }}>ثبت و تماس با من</button>
          </form>
        )}
        {err && <p role="alert" className="text-center text-xs text-danger">{err}</p>}
        <div ref={end} />
      </div>
      <form onSubmit={send} className="flex items-center gap-2 border-t border-line p-2.5">
        <input aria-label="پیام" value={text} onChange={(e) => setText(e.target.value)} placeholder="پیامتان را بنویسید…" className="min-h-11 flex-1 rounded-2xl bg-field px-3 text-sm" disabled={!token} />
        <button aria-label="ارسال" disabled={!text.trim() || busy || !token} className="flex h-11 w-11 items-center justify-center rounded-2xl text-brand-on disabled:opacity-40" style={{ background: color }}><SendHorizonal size={18} className="-scale-x-100" /></button>
      </form>
    </main>
  );
}
