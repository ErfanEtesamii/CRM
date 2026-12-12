"use client";
// Settings → Telegram/Bale bots (SPEC 9.7): link my account with a one-time code, manage group channels.
import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ApiError } from "@/lib/api";
import { Badge, Button, Input, Label, Select } from "@/components/ui";

export default function BotsSettings() {
  const qc = useQueryClient();
  const st = useQuery<any>({ queryKey: ["bots-status"], queryFn: () => api("/bots/status") });
  const ch = useQuery<any[]>({ queryKey: ["bots-channels"], queryFn: () => api("/bots/channels"), retry: false });
  const [codes, setCodes] = useState<Record<string, any>>({});
  const [n, setN] = useState({ name: "", transport: "telegram", chat_id: "", topics: [] as string[] });
  const [msg, setMsg] = useState<{ tone: "ok" | "err"; text: string } | null>(null);
  const bad = (e: unknown) => setMsg({ tone: "err", text: e instanceof ApiError ? e.message : "خطا" });
  const topics: Record<string, string> = st.data?.topics ?? {};
  async function code(t: string) { try { setCodes({ ...codes, [t]: await api("/bots/link-code", { method: "POST", json: { transport: t } }) }); } catch (e) { bad(e); } }
  async function unlink(t: string) { try { await api(`/bots/link/${t}`, { method: "DELETE" }); qc.invalidateQueries({ queryKey: ["bots-status"] }); setMsg({ tone: "ok", text: "اتصال قطع شد" }); } catch (e) { bad(e); } }
  async function add() { try { await api("/bots/channels", { method: "POST", json: n }); setN({ ...n, name: "", chat_id: "" }); qc.invalidateQueries({ queryKey: ["bots-channels"] }); setMsg({ tone: "ok", text: "کانال افزوده شد" }); } catch (e) { bad(e); } }
  async function test(c: any) { try { await api(`/bots/channels/${c.id}/test`, { method: "POST" }); setMsg({ tone: "ok", text: "پیام آزمایشی ارسال شد" }); } catch (e) { bad(e); } }
  async function del(c: any) { try { await api(`/bots/channels/${c.id}`, { method: "DELETE" }); qc.invalidateQueries({ queryKey: ["bots-channels"] }); } catch (e) { bad(e); } }
  return (
    <div className="max-w-4xl space-y-4">
      <h1 className="text-xl font-bold">ربات‌های تلگرام و بله</h1>
      {msg && <p role={msg.tone === "err" ? "alert" : "status"} className={msg.tone === "err" ? "text-sm text-red-600" : "text-sm text-green-700"}>{msg.text}</p>}
      {Object.entries(st.data?.transports ?? {}).map(([t, v]: [string, any]) => (
        <div key={t} className="flex flex-wrap items-center gap-3 rounded-xl border p-3">
          <span className="font-bold">{v.label}</span>
          <Badge tone={v.configured ? "green" : "amber"}>{v.configured ? "ربات تنظیم شده" : "توکن ربات تنظیم نشده"}</Badge>
          <Badge tone={v.linked ? "green" : "stone"}>{v.linked ? "حساب شما متصل است" : "متصل نیست"}</Badge>
          <span className="flex-1" />
          {v.linked ? <Button variant="ghost" onClick={() => unlink(t)}>قطع اتصال</Button> : <Button onClick={() => code(t)}>دریافت کد اتصال</Button>}
          {codes[t] && <p className="w-full text-sm">کد یک‌بارمصرف (۱۵ دقیقه): <b dir="ltr" className="font-mono text-base">{codes[t].code}</b> — در ربات بفرستید: <span dir="ltr">/start {codes[t].code}</span></p>}
        </div>))}
      <h2 className="pt-2 font-bold">کانال‌ها و گروه‌ها</h2>
      {ch.isError && <p className="text-xs text-stone-500">مدیریت کانال‌ها نیاز به دسترسی تنظیمات دارد.</p>}
      {(ch.data ?? []).map((c) => (
        <div key={c.id} className="flex flex-wrap items-center gap-3 rounded-xl border p-3">
          <span className="font-bold">{c.name}</span><Badge>{c.transport}</Badge><span dir="ltr" className="text-xs">{c.chat_id}</span>
          <span className="text-xs text-stone-600">{c.topics.map((x: string) => topics[x] ?? x).join("، ")}</span><span className="flex-1" />
          <Button variant="ghost" onClick={() => test(c)}>آزمایش</Button><Button variant="ghost" onClick={() => del(c)}>حذف</Button>
        </div>))}
      <div className="grid gap-2 rounded-xl border p-3 md:grid-cols-4">
        <div><Label>نام</Label><Input aria-label="نام کانال" value={n.name} onChange={(e) => setN({ ...n, name: e.target.value })} /></div>
        <div><Label>پیام‌رسان</Label><Select aria-label="پیام‌رسان" className="w-full" value={n.transport} onChange={(e) => setN({ ...n, transport: e.target.value })}><option value="telegram">تلگرام</option><option value="bale">بله</option></Select></div>
        <div><Label>شناسه چت</Label><Input dir="ltr" aria-label="شناسه چت" value={n.chat_id} onChange={(e) => setN({ ...n, chat_id: e.target.value })} /></div>
        <div className="flex items-end"><Button onClick={add} disabled={!n.name.trim() || !n.chat_id.trim()}>افزودن</Button></div>
        <div className="flex flex-wrap gap-3 md:col-span-4">{Object.entries(topics).map(([k, l]) => (
          <label key={k} className="flex items-center gap-1 text-sm"><input type="checkbox" checked={n.topics.includes(k)} onChange={(e) => setN({ ...n, topics: e.target.checked ? [...n.topics, k] : n.topics.filter((x) => x !== k) })} />{l}</label>))}</div>
      </div>
    </div>
  );
}
