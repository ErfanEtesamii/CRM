"use client";
// Notes center (Didar «یادداشت‌ها»): every note the user may see, filtered by colleague, hashtag, record kind, date,
// «related to this colleague» and «with attachment». Hashtags are clickable filters; each note links to its record.
import { useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowDownUp, CalendarRange, ChevronLeft, ChevronRight, FileText, Hash, Paperclip, Pin, PinOff, StickyNote, UserRound, X } from "lucide-react";
import { api } from "@/lib/api";
import { faDigits } from "@/lib/fa";
import { ago, jDateTime } from "@/lib/jalali";
import { useUsers } from "@/lib/pipelines";
import { Avatar, Badge, Button, Card, Empty, ErrorState, Glance, JalaliDateInput, ListSkeleton, Num, SearchInput, Select, cn } from "@/components/ui";
import { SegTabs } from "@/components/ui/seg-tabs";

const KINDS = [{ key: "", label: "همه" }, { key: "deal", label: "معامله" }, { key: "case", label: "کارت" }, { key: "person", label: "شخص" }, { key: "company", label: "شرکت" }];
const KIND_LABEL: Record<string, string> = { deal: "معامله", case: "کارت", person: "شخص", company: "شرکت" };
type F = { author_id: string; hashtag: string; kind: string; start: string; end: string; attachments: boolean; related: boolean; q: string; sort: string; page: number };
const empty: F = { author_id: "", hashtag: "", kind: "", start: "", end: "", attachments: false, related: false, q: "", sort: "-created_at", page: 1 };

/** note body with #hashtags as filter chips */
function Body({ text, onTag }: { text: string; onTag: (t: string) => void }) {
  const parts = text.split(/(#[^\s#،؛؟.,!?:;()[\]{}"'«»]+)/g);
  return <p className="whitespace-pre-wrap text-sm leading-7">{parts.map((p, i) => p.startsWith("#")
    ? <button key={i} type="button" onClick={() => onTag(p.slice(1))} className="rounded-md bg-brand-soft px-1 font-bold text-brand hover:bg-accent hover:text-on-accent">{p}</button>
    : <span key={i}>{p}</span>)}</p>;
}

export default function NotesPage() {
  const qc = useQueryClient();
  const [f, setF] = useState<F>(empty);
  const set = (k: keyof F, v: any) => setF((o) => ({ ...o, [k]: v, page: k === "page" ? v : 1 }));
  const qs = new URLSearchParams(Object.entries({ ...f, size: 20 }).filter(([, v]) => v !== "" && v !== false).map(([k, v]) => [k, String(v)])).toString();
  const list = useQuery<any>({ queryKey: ["notes-center", qs], queryFn: () => api(`/notes?${qs}`), placeholderData: (p: any) => p });
  const tags = useQuery<any[]>({ queryKey: ["hashtags"], queryFn: () => api("/hashtags") });
  const users = useUsers();
  const me = useQuery<any>({ queryKey: ["me"], queryFn: () => api("/auth/me") });
  const pin = useMutation({ mutationFn: (n: any) => api(`/notes/${n.id}`, { method: "PATCH", json: { pinned: !n.pinned } }), onSuccess: () => qc.invalidateQueries({ queryKey: ["notes-center"] }) });
  const s = list.data?.stats;
  const pages = list.data ? Math.max(1, Math.ceil(list.data.total / list.data.size)) : 1;
  const [more, setMore] = useState(false);
  const active = Object.entries(f).some(([k, v]) => k !== "page" && k !== "sort" && v !== (empty as any)[k]);
  const activeTags = (tags.data ?? []).filter((t) => t.active);
  return (
    <div className="space-y-4">
      <Glance title="یادداشت‌ها" icon={StickyNote} description="همه‌ی یادداشت‌های معاملات، کارت‌ها و مخاطبان در یک جا؛ با هشتگ دسته‌بندی کنید."
        actions={<Link href="/settings/hashtags"><Button variant="outline"><Hash size={15} aria-hidden /> هشتگ‌ها</Button></Link>}
        groups={s ? [{ tiles: [
          { label: "این ماه", value: <Num>{faDigits(s.month)}</Num>, icon: CalendarRange, tone: "brand", zero: !s.month },
          { label: "مال من", value: <Num>{faDigits(s.mine)}</Num>, icon: UserRound, tone: "info", zero: !s.mine, onClick: () => me.data && setF({ ...empty, author_id: me.data.id }), selected: !!me.data && f.author_id === me.data.id },
          { label: "پیوست‌دار", value: <Num>{faDigits(s.with_files)}</Num>, icon: Paperclip, tone: "warning", zero: !s.with_files, onClick: () => set("attachments", !f.attachments), selected: f.attachments },
          { label: "سنجاق", value: <Num>{faDigits(s.pinned)}</Num>, icon: Pin, tone: "success", zero: !s.pinned },
        ] }] : []} />

      <Card className="space-y-3 !p-3">
        <div className="flex flex-wrap items-center gap-2">
          <SearchInput className="min-w-48 flex-1" placeholder="جستجو در متن یادداشت‌ها" value={f.q} onChange={(e) => set("q", e.target.value)} onClear={() => set("q", "")} />
          <Select aria-label="همکار" value={f.author_id} onChange={(e) => set("author_id", e.target.value)}>
            <option value="">همه‌ی همکاران</option>{(users.data ?? []).map((u: any) => <option key={u.id} value={u.id}>{u.full_name}{u.deleted_at ? " (حذف‌شده)" : ""}</option>)}</Select>
          <Button variant="ghost" aria-expanded={more} onClick={() => setMore(!more)}>فیلتر بیشتر</Button>
          <Button variant="ghost" onClick={() => set("sort", f.sort === "-created_at" ? "created_at" : "-created_at")} title="ترتیب"><ArrowDownUp size={15} aria-hidden /> {f.sort === "-created_at" ? "جدیدترین" : "قدیمی‌ترین"}</Button>
          {active && <Button variant="ghost" className="text-danger" onClick={() => setF(empty)}><X size={15} aria-hidden /> حذف فیلترها</Button>}
        </div>
        {more && <><div className="flex flex-wrap items-center gap-2">
          <div className="flex rounded-xl bg-ov p-1">{KINDS.map((k) => (
            <button key={k.key} onClick={() => set("kind", k.key)} className={cn("min-h-8 rounded-lg px-3 text-sm transition", f.kind === k.key ? "bg-card font-bold shadow-sm" : "text-hint hover:text-text")}>{k.label}</button>))}</div>
          <label className="flex items-center gap-1.5 text-sm"><input type="checkbox" checked={f.related} disabled={!f.author_id} onChange={(e) => set("related", e.target.checked)} /> مرتبط با این همکار هم</label>
          <label className="flex items-center gap-1.5 text-sm"><input type="checkbox" checked={f.attachments} onChange={(e) => set("attachments", e.target.checked)} /> فقط پیوست‌دار</label>
          <JalaliDateInput ariaLabel="از تاریخ" className="w-36" placeholder="از تاریخ" value={f.start} onChange={(v) => set("start", v)} clearable />
          <JalaliDateInput ariaLabel="تا تاریخ" className="w-36" placeholder="تا تاریخ" value={f.end} onChange={(v) => set("end", v)} clearable />
        </div>
        {activeTags.length > 0 && <div className="flex flex-wrap items-center gap-1.5">
          <Hash size={14} className="text-hint" aria-hidden />
          {activeTags.map((t) => <button key={t.id} onClick={() => set("hashtag", f.hashtag === t.name ? "" : t.name)} aria-pressed={f.hashtag === t.name}
            className={cn("rounded-full border px-2.5 py-0.5 text-xs transition", f.hashtag === t.name ? "border-accent bg-accent text-on-accent" : "border-line text-hint hover:text-text")}>{t.name} <Num>{faDigits(t.uses)}</Num></button>)}
        </div>}</>}
      </Card>

      {list.isLoading ? <Card><ListSkeleton rows={6} /></Card> : list.isError ? <Card><ErrorState onRetry={() => list.refetch()} /></Card> : !list.data.items.length ? (
        <Card tone="flat"><Empty icon={<FileText size={22} />} title={active ? "یادداشتی با این فیلترها نیست" : "هنوز یادداشتی ثبت نشده"} hint="یادداشت‌ها از صفحه‌ی هر معامله، کارت یا مخاطب نوشته می‌شوند." /></Card>
      ) : (
        <div className="space-y-2.5">
          <div className="flex items-center gap-2 text-sm text-hint"><Num>{faDigits(list.data.total)}</Num> یادداشت<span className="flex-1" />
            <button aria-label="قبلی" disabled={f.page <= 1} onClick={() => set("page", f.page - 1)} className="flex h-8 w-8 items-center justify-center rounded-md hover:bg-ov disabled:opacity-30"><ChevronRight size={16} /></button>
            <span><Num>{faDigits(f.page)}</Num> از <Num>{faDigits(pages)}</Num></span>
            <button aria-label="بعدی" disabled={f.page >= pages} onClick={() => set("page", f.page + 1)} className="flex h-8 w-8 items-center justify-center rounded-md hover:bg-ov disabled:opacity-30"><ChevronLeft size={16} /></button>
          </div>
          {list.data.items.map((n: any) => (
            <article key={n.id} className={cn("flex gap-3 rounded-2xl border bg-card p-3.5 shadow-sm", n.pinned ? "border-accent" : "border-line")}>
              <Avatar name={n.author} id={n.author_id ?? n.author} size={38} />
              <div className="min-w-0 flex-1 space-y-1.5">
                <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs">
                  <b className="text-sm">{n.author}</b><span className="text-hint" title={jDateTime(n.created_at)}>{ago(n.created_at)}</span>
                  {n.link && <Link href={n.link.href} className="inline-flex max-w-[22rem] items-center gap-1 truncate rounded-full bg-ov px-2 py-0.5 hover:bg-brand-soft hover:text-brand"><Badge tone={n.link.type === "deal" ? "brand" : n.link.type === "case" ? "info" : "neutral"}>{KIND_LABEL[n.link.type]}</Badge><span className="truncate">{n.link.title}</span></Link>}
                  <span className="flex-1" />
                  {n.can_edit && <button aria-label={n.pinned ? "برداشتن سنجاق" : "سنجاق"} onClick={() => pin.mutate(n)} className={cn("flex h-7 w-7 items-center justify-center rounded-md hover:bg-ov", n.pinned ? "text-accent" : "text-hint")}>{n.pinned ? <PinOff size={14} /> : <Pin size={14} />}</button>}
                </div>
                <Body text={n.body} onTag={(t) => set("hashtag", t)} />
                {(n.attachments.length > 0 || n.comments.length > 0) && <div className="flex flex-wrap gap-1.5 text-xs">
                  {n.attachments.map((a: any) => <a key={a.id} href={`/api/v1/attachments/${a.id}`} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 rounded-lg bg-ov px-2 py-1 hover:text-brand"><Paperclip size={12} aria-hidden />{a.name}</a>)}
                  {n.comments.length > 0 && <Badge><Num>{faDigits(n.comments.length)}</Num> نظر</Badge>}
                </div>}
              </div>
            </article>
          ))}
        </div>
      )}
    </div>
  );
}
