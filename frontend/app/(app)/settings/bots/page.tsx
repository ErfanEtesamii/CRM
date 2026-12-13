"use client";
// Settings → Telegram/Bale bots (SPEC 9.7): link my account with a one-time code, manage group channels.
import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ApiError } from "@/lib/api";
import { Bot, Send, Trash2 } from "lucide-react";
import { Badge, Button, Card, Empty, Input, Label, Select } from "@/components/ui";
import { PageHeader } from "@/components/ui/page-header";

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
    <div className="space-y-6">
      <PageHeader title="ربات‌های تلگرام و بله" description="حساب خود را به ربات وصل کنید و اعلان‌ها را به کانال‌ها و گروه‌ها بفرستید." className="!mb-0" />
      {msg && <p role={msg.tone === "err" ? "alert" : "status"} className={`rounded-xl px-4 py-3 text-sm ${msg.tone === "err" ? "bg-danger-soft text-danger" : "bg-success-soft text-success"}`}>{msg.text}</p>}
      <div className="grid gap-4 md:grid-cols-2">
      {Object.entries(st.data?.transports ?? {}).map(([t, v]: [string, any]) => (
        <Card key={t} title={<span className="inline-flex items-center gap-2"><span className="flex h-9 w-9 items-center justify-center rounded-xl bg-brand-soft text-brand"><Bot size={18} aria-hidden /></span>{v.label}</span>}
          action={v.linked ? <Button size="sm" variant="outline" onClick={() => unlink(t)}>قطع اتصال</Button> : <Button size="sm" onClick={() => code(t)}>دریافت کد اتصال</Button>}>
          <div className="flex flex-wrap gap-2">
            <Badge tone={v.configured ? "green" : "amber"}>{v.configured ? "ربات تنظیم شده" : "توکن ربات تنظیم نشده"}</Badge>
            <Badge tone={v.linked ? "green" : "stone"}>{v.linked ? "حساب شما متصل است" : "متصل نیست"}</Badge>
          </div>
          {codes[t] && <p className="mt-3 rounded-md bg-field p-3 text-sm">کد یک‌بارمصرف (۱۵ دقیقه): <b dir="ltr" className="font-mono text-base">{codes[t].code}</b><br />در ربات بفرستید: <span dir="ltr">/start {codes[t].code}</span></p>}
        </Card>))}
      </div>
      <div className="grid items-start gap-4 lg:grid-cols-[1fr_24rem]">
      <Card title="کانال‌ها و گروه‌ها" className="space-y-2">
      {ch.isError && <p className="text-xs text-hint">مدیریت کانال‌ها نیاز به دسترسی تنظیمات دارد.</p>}
      {(ch.data ?? []).map((c) => (
        <div key={c.id} className="flex flex-wrap items-center gap-3 rounded-xl border border-line bg-card px-4 py-3 shadow-sm">
          <span className="font-bold">{c.name}</span><Badge>{c.transport}</Badge><span dir="ltr" className="text-xs">{c.chat_id}</span>
          <span className="text-xs text-hint">{c.topics.map((x: string) => topics[x] ?? x).join("، ")}</span><span className="flex-1" />
          <Button size="sm" variant="ghost" onClick={() => test(c)}><Send size={14} aria-hidden />آزمایش</Button><Button size="sm" variant="ghost" onClick={() => del(c)} aria-label="حذف"><Trash2 size={14} aria-hidden /></Button>
        </div>))}
      {!ch.isError && (ch.data ?? []).length === 0 && <Empty title="هنوز کانالی ثبت نشده" hint="از فرم کناری یک کانال یا گروه اضافه کنید." />}
      </Card>
      <Card title="افزودن کانال" className="grid gap-3">
        <div><Label>نام</Label><Input aria-label="نام کانال" value={n.name} onChange={(e) => setN({ ...n, name: e.target.value })} /></div>
        <div><Label>پیام‌رسان</Label><Select aria-label="پیام‌رسان" className="w-full" value={n.transport} onChange={(e) => setN({ ...n, transport: e.target.value })}><option value="telegram">تلگرام</option><option value="bale">بله</option></Select></div>
        <div><Label>شناسه چت</Label><Input dir="ltr" aria-label="شناسه چت" value={n.chat_id} onChange={(e) => setN({ ...n, chat_id: e.target.value })} /></div>
        <div><Button onClick={add} disabled={!n.name.trim() || !n.chat_id.trim()}>افزودن</Button></div>
        <div className="flex flex-wrap gap-x-4 gap-y-2">{Object.entries(topics).map(([k, l]) => (
          <label key={k} className="flex items-center gap-1 text-sm"><input type="checkbox" checked={n.topics.includes(k)} onChange={(e) => setN({ ...n, topics: e.target.checked ? [...n.topics, k] : n.topics.filter((x) => x !== k) })} />{l}</label>))}</div>
      </Card>
      </div>
    </div>
  );
}
