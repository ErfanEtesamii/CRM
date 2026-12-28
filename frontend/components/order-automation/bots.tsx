"use client";
import { useState } from "react";
import { Search, Send } from "lucide-react";
import { api } from "@/lib/api";
import { faDigits } from "@/lib/fa";
import { Button, Card, Input, Label, useToast } from "@/components/ui";
import { Text, Toggle, type Save } from "./shared";

export default function Messenger({ name, title, value, save }: { name: "telegram" | "bale"; title: string; value: any; save: Save }) {
  const [v, setV] = useState({ ...value, chats: value.chats.length ? value.chats : [{ id: "", name: "" }] });
  const chat = (i: number, key: "id" | "name", text: string) => setV({ ...v, chats: v.chats.map((c: any, j: number) => j === i ? { ...c, [key]: text } : c) });
  const toast = useToast();
  const [busy, setBusy] = useState("");
  const [found, setFound] = useState<{ id: string; name: string }[] | null>(null);
  const [results, setResults] = useState<any[] | null>(null);
  async function run(what: "test" | "chats") {
    setBusy(what);
    try {
      if (what === "test") setResults((await api(`/ordersync/bots/${name}/test`, { method: "POST" })).results);
      else setFound(await api(`/ordersync/bots/${name}/chats`));
    } catch (e) { toast.error((e as Error).message); } finally { setBusy(""); }
  }
  function add(c: { id: string; name: string }) {
    setV((x: any) => ({ ...x, chats: [...x.chats.filter((y: any) => y.id && y.id !== c.id), c] }));
    setFound((list) => (list ?? []).filter((y) => y.id !== c.id));
  }
  return (
    <Card title={title} className="space-y-3"
      summary={!value.enabled ? (value.has_token ? "توکن ثبت شده، ارسال خاموش" : "هنوز وصل نشده") : `روشن، ${faDigits(value.chats.length)} گیرنده`}>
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
      <div className="flex flex-wrap gap-2">
        <Button onClick={async () => { const { has_token: _, ...body } = v; if (await save({ [name]: body })) setV((x: any) => ({ ...x, token: "" })); }}>ذخیره</Button>
        <Button variant="outline" loading={busy === "chats"} onClick={() => run("chats")}><Search size={16} aria-hidden /> یافتن شناسه‌ها</Button>
        <Button variant="outline" loading={busy === "test"} onClick={() => run("test")}><Send size={16} aria-hidden /> پیام آزمایشی</Button>
      </div>
      {found && (found.length === 0 ? <p className="text-sm text-hint">کسی پیدا نشد. در {title} به ربات یک پیام بدهید و دوباره بزنید.</p> : (
        <ul className="space-y-1">{found.map((c) => <li key={c.id} className="flex items-center justify-between gap-2 rounded-xl bg-ov px-3 py-2 text-sm"><span>{c.name} <span dir="ltr" className="text-hint">{c.id}</span></span><Button size="sm" variant="secondary" onClick={() => add(c)}>افزودن</Button></li>)}</ul>
      ))}
      {results && <ul className="space-y-1 text-sm">{results.map((r) => <li key={r.id} className={r.ok ? "text-success" : "text-danger"}>{r.name || r.id}: {r.ok ? "رسید" : r.error}</li>)}</ul>}
      <p className="text-xs text-hint">اول ذخیره کنید، بعد آزمایش کنید. برای یافتن شناسه‌ها، اتوماسیون باید متوقف باشد.</p>
    </Card>
  );
}
