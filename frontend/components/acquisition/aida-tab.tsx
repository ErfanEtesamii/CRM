"use client";
// Website sales assistant (Didar «آیدا»): conversations on the left, the assistant's knowledge and behaviour on the right.
import { useEffect, useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bot, Code2, MessagesSquare, Plus, Sparkles, Trash2, UserCheck } from "lucide-react";
import { api } from "@/lib/api";
import { faDigits } from "@/lib/fa";
import { ago, jDateTime } from "@/lib/jalali";
import { useUsers } from "@/lib/pipelines";
import { Badge, Button, Card, Drawer, Empty, Field, Input, ListSkeleton, Num, Select, Switch, Textarea, cn, useToast } from "@/components/ui";
import { LinkRow } from "./shared";

export default function AidaTab() {
  const [open, setOpen] = useState<string | null>(null);
  const chats = useQuery<any>({ queryKey: ["chats"], queryFn: () => api("/acquisition/chats"), refetchInterval: 30_000 });
  const me = useQuery<any>({ queryKey: ["me"], queryFn: () => api("/auth/me") });
  const canManage = (me.data?.permissions ?? []).includes("acquisition.manage");
  return (
    <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_460px]">
      <Card title="گفتگوهای سایت" action={chats.data && <span className="flex gap-1.5"><Badge tone="brand">این ماه <Num>{faDigits(chats.data.month)}</Num></Badge><Badge tone="success">سرنخ <Num>{faDigits(chats.data.leads)}</Num></Badge></span>}>
        {chats.isLoading ? <ListSkeleton rows={5} /> : !chats.data?.items.length ? <Empty icon={<MessagesSquare size={22} />} title="هنوز گفتگویی نیامده" hint="کد ویجت را روی سایت بگذارید؛ هر گفتگو اینجا دیده می‌شود و با گرفتن شماره، سرنخ می‌سازد." /> : (
          <ul className="divide-y divide-line">{chats.data.items.map((c: any) => (
            <li key={c.id}><button onClick={() => setOpen(c.id)} className="flex w-full items-center gap-3 py-2.5 text-start hover:bg-ov">
              <span className={cn("flex h-9 w-9 shrink-0 items-center justify-center rounded-xl", c.status === "lead" ? "bg-success-soft text-success" : "bg-ov text-hint")}>{c.status === "lead" ? <UserCheck size={16} /> : <Bot size={16} />}</span>
              <div className="min-w-0 flex-1 leading-tight"><b className="text-sm">{c.name || (c.mobile ? <bdi dir="ltr">{faDigits(c.mobile)}</bdi> : "بازدیدکننده")}</b>
                <div className="truncate text-[11px] text-hint" dir="auto">{c.page_url?.replace(/^https?:\/\//, "") || "—"}</div></div>
              <Badge tone="neutral"><Num>{faDigits(c.messages)}</Num> پیام</Badge>
              {c.status === "lead" && <Badge tone="success">سرنخ</Badge>}
              <span className="w-20 text-left text-[11px] text-hint">{ago(c.last_at)}</span>
            </button></li>))}</ul>
        )}
      </Card>
      {canManage ? <Setup /> : <Card title="دستیار فروش"><p className="text-sm text-hint">تنظیم دستیار با مدیر است.</p></Card>}
      <Transcript id={open} onClose={() => setOpen(null)} />
    </div>
  );
}

function Transcript({ id, onClose }: { id: string | null; onClose: () => void }) {
  const q = useQuery<any>({ queryKey: ["chat", id], queryFn: () => api(`/acquisition/chats/${id}`), enabled: !!id });
  const c = q.data;
  return (
    <Drawer open={!!id} onClose={onClose} title={c ? (c.name || "گفتگو") : "گفتگو"} side="left">
      <div className="space-y-2 p-3">
        {c && <div className="flex flex-wrap gap-2 text-xs">{c.mobile && <Badge><bdi dir="ltr">{faDigits(c.mobile)}</bdi></Badge>}{c.item_id && <Link href={`/cases/${c.item_id}`}><Badge tone="success">کارت سرنخ</Badge></Link>}{c.person_id && <Link href={`/people/${c.person_id}`}><Badge tone="brand">پرونده</Badge></Link>}</div>}
        {q.isLoading ? <ListSkeleton rows={4} /> : c?.messages.map((m: any, i: number) => (
          <div key={i} className={cn("flex", m.role === "visitor" ? "justify-start" : "justify-end")}>
            <p className={cn("max-w-[85%] whitespace-pre-wrap rounded-2xl px-3 py-2 text-sm leading-7", m.role === "visitor" ? "bg-brand text-brand-on" : "bg-ov")} title={jDateTime(m.at)}>{m.text}</p>
          </div>))}
      </div>
    </Drawer>
  );
}

function Setup() {
  const qc = useQueryClient(); const toast = useToast();
  const q = useQuery<any>({ queryKey: ["aida"], queryFn: () => api("/acquisition/aida") });
  const pls = useQuery<any>({ queryKey: ["pipelines", "case"], queryFn: () => api("/pipelines?kind=case") });
  const users = useUsers();
  const [v, setV] = useState<any>(null);
  useEffect(() => { if (q.data) setV(q.data); }, [q.data]);
  const set = (k: string, x: any) => setV((o: any) => ({ ...o, [k]: x }));
  const save = useMutation({
    mutationFn: () => api("/acquisition/aida", { method: "PUT", json: { ...v, faq: v.faq.filter((f: any) => f.q && f.a) } }),
    onSuccess: () => { toast.success("دستیار ذخیره شد"); qc.invalidateQueries({ queryKey: ["aida"] }); qc.invalidateQueries({ queryKey: ["marketplace"] }); },
    onError: (e: any) => toast.error(e.message),
  });
  if (!v) return <Card><ListSkeleton rows={6} /></Card>;
  return (
    <Card title={<span className="flex items-center gap-2"><Bot size={16} aria-hidden /> دستیار فروش سایت</span>} action={<Switch checked={v.enabled} onChange={(x) => set("enabled", x)} label="روشن" />}>
      <div className="space-y-3 text-sm">
        <div className={cn("flex items-center gap-2 rounded-xl p-2.5 text-xs", v.ai_enabled ? "bg-success-soft text-success" : "bg-warning-soft text-warning")}>
          <Sparkles size={14} aria-hidden />{v.ai_enabled ? "پاسخ‌ها با هوش مصنوعی و بر پایه‌ی دانسته‌های زیر نوشته می‌شوند." : "هوش مصنوعی خاموش است؛ دستیار از پرسش‌های پرتکرار پاسخ می‌دهد و بقیه را به همکاران می‌سپارد."}
        </div>
        <div className="grid grid-cols-[1fr_90px] gap-2">
          <Field label="نام دستیار">{(p) => <Input {...p} value={v.name} onChange={(e) => set("name", e.target.value)} />}</Field>
          <Field label="رنگ">{(p) => <input {...p} type="color" value={v.color} onChange={(e) => set("color", e.target.value)} className="h-10 w-full rounded-md border border-line bg-field" />}</Field>
        </div>
        <Field label="پیام خوش‌آمد">{(p) => <Input {...p} value={v.greeting} onChange={(e) => set("greeting", e.target.value)} />}</Field>
        <Field label="درباره‌ی کسب‌وکار" hint="محصولات، شرایط ارسال، ساعات کاری…؛ دستیار فقط از این‌ها جواب می‌دهد">{(p) => <Textarea {...p} rows={3} value={v.about} onChange={(e) => set("about", e.target.value)} />}</Field>
        <div>
          <div className="mb-1 flex items-center"><span className="flex-1 font-medium text-hint">پرسش‌های پرتکرار</span><Button size="sm" variant="ghost" onClick={() => set("faq", [...v.faq, { q: "", a: "" }])}><Plus size={14} aria-hidden /> پرسش</Button></div>
          <div className="space-y-1.5">{v.faq.map((f: any, i: number) => (
            <div key={i} className="flex gap-1.5 rounded-xl border border-line bg-card2 p-1.5">
              <div className="flex-1 space-y-1"><Input aria-label="پرسش" placeholder="پرسش" value={f.q} onChange={(e) => set("faq", v.faq.map((x: any, j: number) => (j === i ? { ...x, q: e.target.value } : x)))} />
                <Textarea aria-label="پاسخ" rows={2} placeholder="پاسخ" value={f.a} onChange={(e) => set("faq", v.faq.map((x: any, j: number) => (j === i ? { ...x, a: e.target.value } : x)))} /></div>
              <button aria-label="حذف" onClick={() => set("faq", v.faq.filter((_: any, j: number) => j !== i))} className="flex h-8 w-8 items-center justify-center rounded-md text-hint hover:bg-danger-soft hover:text-danger"><Trash2 size={14} /></button>
            </div>))}</div>
        </div>
        <div className="grid grid-cols-2 gap-2">
          <Field label="کاریز سرنخ">{(p) => <Select {...p} className="w-full" value={v.pipeline_id} onChange={(e) => set("pipeline_id", e.target.value)}><option value="">فقط شخص</option>{(pls.data?.items ?? []).map((x: any) => <option key={x.id} value={x.id}>{x.name}</option>)}</Select>}</Field>
          <Field label="مسئول سرنخ">{(p) => <Select {...p} className="w-full" value={v.owner_id} onChange={(e) => set("owner_id", e.target.value)}><option value="">بدون مسئول</option>{(users.data ?? []).filter((u: any) => !u.deleted_at || u.id === v.owner_id).map((u: any) => <option key={u.id} value={u.id}>{u.full_name}</option>)}</Select>}</Field>
          <Field label="شماره بخواهد بعد از">{(p) => <Select {...p} className="w-full" value={v.ask_contact_after} onChange={(e) => set("ask_contact_after", Number(e.target.value))}>{[1, 2, 3, 4, 5].map((n) => <option key={n} value={n}>{faDigits(n)} پیام</option>)}</Select>}</Field>
        </div>
        <Field label="درخواست شماره">{(p) => <Input {...p} value={v.contact_prompt} onChange={(e) => set("contact_prompt", e.target.value)} />}</Field>
        <Field label="وقتی جواب را نمی‌داند">{(p) => <Input {...p} value={v.fallback} onChange={(e) => set("fallback", e.target.value)} />}</Field>
        <Field label="تشکر پس از ثبت شماره">{(p) => <Input {...p} value={v.thanks} onChange={(e) => set("thanks", e.target.value)} />}</Field>
        <div className="space-y-1.5 rounded-xl bg-ov p-3">
          <div className="flex items-center gap-1.5 font-medium"><Code2 size={14} aria-hidden /> روی سایت</div>
          <LinkRow url={v.chat_link} />
          <button onClick={() => { navigator.clipboard.writeText(v.embed_code).then(() => toast.success("کد ویجت کپی شد")); }} className="w-full truncate rounded-lg bg-field px-2 py-1.5 text-left text-xs text-hint hover:text-text" dir="ltr" title="کپی">{v.embed_code}</button>
        </div>
        <div className="flex justify-end"><Button loading={save.isPending} onClick={() => save.mutate()}>ذخیره</Button></div>
      </div>
    </Card>
  );
}
