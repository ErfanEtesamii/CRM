"use client";
// History timeline for the deal/case detail page: the tabbed section, the list itself, one note card, and the
// "see more + filter" expanded view opened from it.
import { useMemo, useState } from "react";
import { Maximize2, Pin, X } from "lucide-react";
import { api } from "@/lib/api";
import { faDigits } from "@/lib/fa";
import { jDateTime } from "@/lib/jalali";
import { Button, Card as Box, cn, Empty, Input, Modal, Select } from "@/components/ui";
import { Reactions, type ActivityUI } from "@/components/activities/activity-ui";
import TypeIcon from "@/components/activities/type-icon";

const TABS = [["all", "همه"], ["activities", "فعالیت‌ها"], ["notes", "یادداشت‌ها"], ["attachments", "پیوست‌ها"], ["changes", "سابقه"]];

export function Timeline({ items, ui, onChange }: { items: any[]; ui?: ActivityUI; onChange?: () => void }) {
  if (!items.length) return <Empty title="هنوز چیزی ثبت نشده" />;
  return (
    <ol className="space-y-3">
      {items.map((e, i) => {
        if (e.type === "activity") {
          const a = e.a;
          return (
            <li key={`a${a.id}`} className="flex gap-3 text-sm" data-testid="timeline-activity">
              <span className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-success-soft" aria-hidden><TypeIcon icon={a.type?.icon} color={a.type?.color} size={14} /></span>
              <div className="flex-1">
                <button className="text-right font-medium hover:text-brand" onClick={() => ui?.openDetail(a.id)}>{a.title}</button>
                {a.result && <p className="text-hint">{a.result}</p>}
                <p className="text-xs text-hint">{jDateTime(a.done_at)}<span className="mx-1">|</span>{a.owner.name}<span className="mx-1">|</span>{a.type?.name}{a.comments ? ` | ${faDigits(a.comments)} نظر` : ""}</p>
              </div>
            </li>
          );
        }
        if (e.type === "note") return <NoteItem key={`n${e.n.id}`} n={e.n} onChange={onChange} />;
        if (e.type === "file") return (
          <li key={`f${e.f.id}`} className="text-sm"><a className="text-brand" href="#" onClick={async (ev) => { ev.preventDefault(); const { download } = await import("@/lib/api"); download(`/attachments/${e.f.id}`, e.f.name); }}>📎 {e.f.name}</a> <span className="text-xs text-hint">{jDateTime(e.at)}</span></li>
        );
        return (
          <li key={i} className="flex gap-3 text-sm">
            <span className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-ov text-xs font-bold text-hint " aria-hidden>{(e.actor || "س")[0]}</span>
            <div>
              <p>{e.text}</p>
              <p className="text-xs text-hint">{jDateTime(e.at)}<span className="mx-1">|</span>{e.type === "stage" ? "جابه‌جایی مرحله" : "تغییر"}</p>
            </div>
          </li>
        );
      })}
    </ol>
  );
}

function NoteItem({ n, onChange }: { n: any; onChange?: () => void }) {
  const [c, setC] = useState("");
  return (
    <li className={cn("rounded-lg border p-2 text-sm", n.pinned ? "border-warning bg-warning-soft" : "border-line")} data-testid="timeline-note">
      <div className="flex items-center gap-2 text-xs text-hint">
        <span className="font-medium text-hint">{n.author}</span><span>{jDateTime(n.created_at)}</span>
        <button className="mr-auto" aria-label={n.pinned ? "برداشتن سنجاق" : "سنجاق کردن"} onClick={async () => { await api(`/notes/${n.id}`, { method: "PATCH", json: { pinned: !n.pinned } }); onChange?.(); }}><Pin size={12} className={n.pinned ? "text-warning" : ""} /></button>
        {n.can_edit && <button aria-label="حذف یادداشت" onClick={async () => { if (confirm("یادداشت حذف شود؟")) { await api(`/notes/${n.id}`, { method: "DELETE" }); onChange?.(); } }}><X size={12} /></button>}
      </div>
      <p className="mt-1 whitespace-pre-wrap">{n.body}</p>
      {n.attachments.map((f: any) => <p key={f.id} className="text-xs">📎 {f.name}</p>)}
      <div className="mt-1 flex items-center gap-2"><Reactions target="note" id={n.id} list={n.reactions} onChange={() => onChange?.()} /></div>
      {n.comments.map((x: any) => <p key={x.id} className="mt-1 rounded bg-card p-1 text-xs"><b>{x.author}:</b> {x.body}</p>)}
      <form className="mt-1 flex gap-1" onSubmit={async (ev) => { ev.preventDefault(); if (!c.trim()) return; await api("/comments", { method: "POST", json: { parent_type: "note", parent_id: n.id, body: c } }); setC(""); onChange?.(); }}>
        <Input value={c} onChange={(ev) => setC(ev.target.value)} placeholder="نظر…" aria-label="نظر روی یادداشت" className="py-1 text-xs" />
      </form>
    </li>
  );
}

function BigTimeline({ items }: { items: any[] }) {
  const [type, setType] = useState("");
  const [who, setWho] = useState("");
  const actors = useMemo(() => Array.from(new Set(items.map((i) => i.actor).filter(Boolean))), [items]);
  const shown = items.filter((i) => (!type || i.type === type) && (!who || i.actor === who));
  return (
    <div className="space-y-3">
      <div className="flex gap-2">
        <Select value={type} onChange={(e) => setType(e.target.value)} aria-label="نوع"><option value="">همه انواع</option><option value="stage">جابه‌جایی مرحله</option><option value="audit">تغییر فیلدها</option></Select>
        <Select value={who} onChange={(e) => setWho(e.target.value)} aria-label="کاربر"><option value="">همه کاربران</option>{actors.map((a) => <option key={a}>{a}</option>)}</Select>
      </div>
      <div className="max-h-[60vh] overflow-y-auto"><Timeline items={shown} /></div>
    </div>
  );
}

/** The whole «تاریخچه» card: tabs, sort toggle, the "see bigger" modal, and the list. */
export default function TimelineSection({ tab, setTab, asc, setAsc, items, allItems, ui, onChange }: {
  tab: string; setTab: (t: string) => void; asc: boolean; setAsc: (f: (a: boolean) => boolean) => void;
  items: any[]; allItems: any[]; ui?: ActivityUI; onChange?: () => void;
}) {
  const [big, setBig] = useState(false);
  return (
    <Box>
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <p className="font-medium">تاریخچه</p>
        <div role="tablist" className="flex gap-1 text-sm">
          {TABS.map(([k, l]) => <button key={k} role="tab" aria-selected={tab === k} onClick={() => setTab(k)} className={cn("rounded-lg px-2 py-1", tab === k ? "bg-brand-soft text-brand" : "text-hint")}>{l}</button>)}
        </div>
        <Button variant="ghost" className="mr-auto" onClick={() => setAsc((a) => !a)}>{asc ? "قدیمی‌ترین اول" : "جدیدترین اول"}</Button>
        <Button variant="ghost" onClick={() => setBig(true)}><Maximize2 size={14} /> بزرگ‌تر ببین و فیلتر کن</Button>
      </div>
      <Timeline items={items} ui={ui} onChange={onChange} />
      <Modal open={big} onClose={() => setBig(false)} title="تاریخچه">
        <BigTimeline items={allItems} />
      </Modal>
    </Box>
  );
}
