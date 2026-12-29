"use client";
// Shared activity interactions: new / edit form modal, detail with comments and reactions, completion with
// result and outcome, postpone, delete, and the «فعالیت بعدی را برنامه‌ریزی کنید» prompt (SPEC 5.3).
import { useState, type ReactNode } from "react";
import Link from "next/link";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { AlarmClock, Check, Clock, MessageSquare, Paperclip, Pencil, Phone, Repeat, Trash2, X } from "lucide-react";
import { api, ApiError, download } from "@/lib/api";
import { faDigits } from "@/lib/fa";
import { jDateTime } from "@/lib/jalali";
import { isoToJ, timeText, useActivityTypes, type Activity } from "@/lib/activities";
import { Avatar, Badge, Button, cn, Input, Modal, Select, useFlash } from "@/components/ui";
import ActivityForm, { type Links } from "./activity-form";
import TypeIcon from "./type-icon";
import HashtagChips from "./hashtag-chips";
import { longDate, longDateTime } from "./activity-card";

export function useActivityUI(onChanged?: () => void) {
  const qc = useQueryClient();
  const types = useActivityTypes();
  const [form, setForm] = useState<{ links?: Links; activity?: any } | null>(null);
  const [detail, setDetail] = useState<string | null>(null);
  const [completing, setCompleting] = useState<Activity | null>(null);
  const [nextFor, setNextFor] = useState<any[]>([]);
  const flash = useFlash();

  const changed = () => {
    qc.invalidateQueries({ queryKey: ["activities"] });
    qc.invalidateQueries({ queryKey: ["act-cal"] });
    qc.invalidateQueries({ queryKey: ["my-day"] });
    qc.invalidateQueries({ queryKey: ["timeline"] });
    qc.invalidateQueries({ queryKey: ["item"] });
    if (detail) qc.invalidateQueries({ queryKey: ["activity", detail] });
    onChanged?.();
  };

  async function complete(a: Activity, result?: string, outcome?: string) {
    const t = types.data?.types.find((x) => x.id === a.type?.id);
    if (result === undefined && (a.requires_result || (t?.outcomes?.length ?? 0) > 0)) { setCompleting(a); return; }
    try {
      const r = await api(`/activities/${a.id}/complete`, { method: "POST", json: { result: result || null, outcome: outcome || null } });
      setCompleting(null);
      changed();
      flash(r.next ? `انجام شد. نوبت بعدی: ${isoToJ(r.next.due_date)}` : "انجام شد");
      if (r.needs_next?.length) setNextFor(r.needs_next);
    } catch (e) { flash((e as ApiError).message); }
  }
  async function act(path: string, json: any = {}, method = "POST") {
    try { const r = await api(path, { method, json }); changed(); return r; } catch (e) { flash((e as ApiError).message); return null; }
  }

  const modals: ReactNode = (
    <>
      {form && (
        <Wide title={form.activity ? "ویرایش فعالیت" : "افزودن فعالیت جدید"} onClose={() => setForm(null)}>
          <ActivityForm activity={form.activity} links={form.links} onCancel={() => setForm(null)}
            onSaved={(r) => { setForm(null); changed(); flash("ذخیره شد"); if (r?.needs_next?.length) setNextFor(r.needs_next); }} />
        </Wide>
      )}
      {detail && <Detail id={detail} onClose={() => setDetail(null)} ui={{ complete, act, flash, edit: (a: any) => { setDetail(null); setForm({ activity: a }); }, openNew: (links?: Links) => setForm({ links }) }} />}
      <CompleteDialog a={completing} onClose={() => setCompleting(null)} onDone={(res, out) => completing && complete(completing, res, out)} outcomes={types.data?.types.find((x) => x.id === completing?.type?.id)?.outcomes ?? []} />
      <Modal open={nextFor.length > 0} onClose={() => setNextFor([])} title="فعالیت بعدی را برنامه‌ریزی کنید">
        <p className="mb-3 text-sm">این موارد هیچ فعالیت برنامه‌ریزی‌شده‌ای ندارند. هر مورد باز همیشه باید یک قدم بعدی داشته باشد.</p>
        <ul className="mb-4 space-y-2 text-sm">
          {nextFor.map((i) => (
            <li key={i.id} className="flex items-center justify-between gap-2">
              <span>{i.title}</span>
              <Button onClick={() => { setNextFor(nextFor.filter((x) => x.id !== i.id)); setForm({ links: { item: { id: i.id, title: i.title, kind: i.kind } } }); }}>برنامه‌ریزی</Button>
            </li>
          ))}
        </ul>
        <div className="flex justify-end"><Button variant="ghost" onClick={() => setNextFor([])}>بعداً</Button></div>
      </Modal>
    </>
  );
  return {
    openNew: (links?: Links) => setForm({ links }),
    openEdit: async (id: string) => setForm({ activity: await api(`/activities/${id}`) }),
    openDetail: (id: string) => setDetail(id),
    complete, act, modals, flash,
    /** after an inline form saved: refresh lists and show the «next activity» prompt if needed */
    refresh: (r?: any) => { changed(); if (r?.needs_next?.length) setNextFor(r.needs_next); },
  };
}

export type ActivityUI = ReturnType<typeof useActivityUI>;

function Wide({ title, onClose, children }: { title: string; onClose: () => void; children: ReactNode }) {
  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-scrim px-4" onClick={onClose}>
      <div role="dialog" aria-label={title} className="my-8 w-full max-w-4xl rounded-xl bg-card p-5 shadow-xl " onClick={(e) => e.stopPropagation()}>
        <div className="mb-4 flex items-center gap-2 border-b border-line pb-3">
          <h2 className="title-bar flex-1 text-lg font-bold">{title}</h2>
          <button type="button" aria-label="بستن" onClick={onClose} className="rounded-full p-1.5 text-hint hover:bg-ov hover:text-text"><X size={18} /></button>
        </div>
        {children}
      </div>
    </div>
  );
}

function CompleteDialog({ a, onClose, onDone, outcomes }: { a: Activity | null; onClose: () => void; onDone: (result: string, outcome: string) => void; outcomes: { value: string; label: string }[] }) {
  const [result, setResult] = useState("");
  const [outcome, setOutcome] = useState("");
  if (!a) return null;
  return (
    <Modal open onClose={onClose} title={`انجام «${a.title}»`}>
      <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); onDone(result, outcome); setResult(""); setOutcome(""); }}>
        {outcomes.length > 0 && (
          <div className="flex flex-wrap gap-2" role="radiogroup" aria-label="پیامد">
            {outcomes.map((o) => (
              <button key={o.value} type="button" role="radio" aria-checked={outcome === o.value} onClick={() => setOutcome(o.value)}
                className={cn("rounded-full border px-3 py-1 text-sm", outcome === o.value ? "border-brand bg-brand-soft text-brand" : "border-line")}>{o.label}</button>
            ))}
          </div>
        )}
        <textarea value={result} onChange={(e) => setResult(e.target.value)} rows={3} aria-label="نتیجه"
          placeholder={a.requires_result ? "نتیجه را بنویسید (الزامی)" : "نتیجه (اختیاری)"} className="w-full rounded-lg border p-2 text-sm" required={a.requires_result} />
        <div className="flex justify-end gap-2"><Button type="button" variant="ghost" onClick={onClose}>انصراف</Button><Button type="submit">ثبت انجام</Button></div>
      </form>
    </Modal>
  );
}

type DetailUI = {
  complete: (a: Activity, result?: string, outcome?: string) => Promise<void>; act: (p: string, j?: any, m?: string) => Promise<any>;
  edit: (a: any) => void; openNew: (links?: Links) => void; flash: (text: string) => void;
};

function Detail({ id, onClose, ui }: { id: string; onClose: () => void; ui: DetailUI }) {
  const qc = useQueryClient();
  const types = useActivityTypes();
  const d = useQuery<any>({ queryKey: ["activity", id], queryFn: () => api(`/activities/${id}`) });
  const [comment, setComment] = useState("");
  const [commenting, setCommenting] = useState(false);
  const [result, setResult] = useState("");
  const [outcome, setOutcome] = useState("");
  const a = d.data;
  const reload = () => qc.invalidateQueries({ queryKey: ["activity", id] });
  const outcomes = types.data?.types.find((x) => x.id === a?.type?.id)?.outcomes ?? [];

  async function upload(file: File) {
    const body = new FormData();
    body.append("target_type", "activity"); body.append("target_id", id); body.append("file", file);
    try { await api("/attachments", { method: "POST", body }); reload(); } catch (e) { ui.flash((e as ApiError).message); }
  }
  async function saveAndNew() {
    if (result.trim() && !(await ui.act(`/activities/${id}`, { data: { result } }, "PATCH"))) return;
    const item = a.deal ?? a.case;
    onClose();
    ui.openNew({
      ...(a.person && { person: { id: a.person.id, title: a.person.name } }),
      ...(a.company && { company: { id: a.company.id, title: a.company.name } }),
      ...(item && { item: { id: item.id, title: item.title, kind: item.kind } }),
    });
  }
  async function done() {
    if (a.requires_result && !result.trim() && !a.result) { ui.flash("برای بستن این فعالیت نتیجه را بنویسید"); return; }
    onClose();
    await ui.complete(a, result.trim() || a.result || "", outcome);
  }

  return (
    <Modal open onClose={onClose} title="جزئیات فعالیت" size="lg">
      {!a ? <p className="text-sm text-hint">{d.error ? (d.error as Error).message : "در حال بارگذاری…"}</p> : (
        <div className="space-y-4 text-sm">
          <div className="space-y-3 rounded-xl border border-line p-4">
            <div className="flex items-center gap-2">
              <TypeIcon icon={a.type?.icon} color={a.type?.color} size={20} />
              <p className="flex-1 text-base font-bold">{a.type?.name}</p>
              {a.overdue && <Badge tone="red">تاریخ گذشته</Badge>}
              {a.chronic_delay && <Badge tone="amber">{faDigits(a.postponed_count)} بار تعویق</Badge>}
              {a.can_edit && <button type="button" aria-label="ویرایش" className="rounded-md p-1.5 text-hint hover:bg-ov hover:text-text" onClick={() => ui.edit(a)}><Pencil size={16} /></button>}
              {a.can_edit && <button type="button" aria-label="حذف" className="rounded-md p-1.5 text-hint hover:bg-ov hover:text-danger" onClick={async () => {
                const scope = a.recurring && confirm("کل سری تکرار متوقف شود؟ (انصراف = فقط همین)") ? "following" : "this";
                if (!confirm(`«${a.title}» حذف شود؟`)) return;
                if (await ui.act(`/activities/${id}?scope=${scope}`, undefined, "DELETE")) onClose();
              }}><Trash2 size={16} /></button>}
            </div>
            {a.title !== a.type?.name && <p className="whitespace-pre-wrap leading-7">{a.title}</p>}
            {a.description && a.description !== a.title && <p className="whitespace-pre-wrap leading-7">{a.description}</p>}
            <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
              <span className="flex items-center gap-1.5 text-xs text-hint"><Avatar name={a.owner.name} id={a.owner.id} size={26} />{a.owner.name}</span>
              <LinksLine a={a} />
            </div>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className={cn("text-sm", a.overdue ? "text-danger" : "text-success")}>زمان برنامه‌ریزی شده: {longDate(a.due_date, a.due_time)}</p>
              <Button size="sm" variant="outline" onClick={() => setCommenting((v) => !v)}><MessageSquare size={14} /> ثبت نظر</Button>
            </div>
            {a.recurrence_text && <p className="flex items-center gap-1 text-xs text-hint"><Repeat size={12} /> {a.recurrence_text}</p>}
            {a.reminders?.length > 0 && <p className="flex items-center gap-1 text-xs text-hint"><AlarmClock size={12} /> یادآور: {a.reminders.map((r: any) => `${faDigits(r.offset_min)} دقیقه قبل${r.sent ? " (ارسال شد)" : ""}`).join("، ")}</p>}
          </div>

          {a.comments_list.map((c: any) => <p key={c.id} className="rounded bg-ov p-2"><b>{c.author}:</b> {c.body} <span className="text-xs text-hint">{jDateTime(c.created_at)}</span></p>)}
          {commenting && (
            <form className="flex gap-2" onSubmit={async (e) => { e.preventDefault(); if (!comment.trim()) return; await api("/comments", { method: "POST", json: { parent_type: "activity", parent_id: id, body: comment } }); setComment(""); reload(); }}>
              <Input value={comment} onChange={(e) => setComment(e.target.value)} placeholder="نظر بنویسید…" aria-label="نظر" />
              <Button type="submit">ارسال</Button>
            </form>
          )}

          {a.done ? (
            <div className="rounded-xl bg-warning-soft p-3">
              <p className="whitespace-pre-wrap">نتیجه: {a.result || "—"} {a.outcome && `· ${types.data?.outcomes?.[a.outcome] ?? ""}`}</p>
              {a.done_at && <p className="mt-1 text-xs text-hint">{longDateTime(a.done_at)}، انجام شده توسط {a.done_by_name ?? a.owner.name}</p>}
            </div>
          ) : a.can_edit && (
            <div className="space-y-2">
              <p>نتیجه‌ی فعالیت خود را یادداشت کنید:</p>
              {outcomes.length > 0 && (
                <div className="flex flex-wrap gap-2" role="radiogroup" aria-label="پیامد">
                  {outcomes.map((o: { value: string; label: string }) => (
                    <button key={o.value} type="button" role="radio" aria-checked={outcome === o.value} onClick={() => setOutcome(o.value)}
                      className={cn("rounded-full border px-3 py-1", outcome === o.value ? "border-brand bg-brand-soft text-brand" : "border-line")}>{o.label}</button>
                  ))}
                </div>
              )}
              <textarea value={result} onChange={(e) => setResult(e.target.value)} rows={5} aria-label="نتیجه" placeholder="متن خود را بنویسید" className="w-full rounded-lg border border-line bg-field p-3" />
              <HashtagChips body={result} onAdd={(t) => setResult((b) => `${b.trimEnd()} #${t} `.trimStart())} />
            </div>
          )}

          <div className="space-y-1">
            {a.attachments.map((f: any) => <button key={f.id} type="button" className="block text-brand hover:underline" onClick={() => download(`/attachments/${f.id}`, f.name)}>📎 {f.name}</button>)}
            <label className="inline-flex cursor-pointer items-center gap-1 text-hint hover:text-brand"><Paperclip size={15} /> پیوست فایل
              <input type="file" className="sr-only" onChange={(e) => { const f = e.target.files?.[0]; if (f) upload(f); e.target.value = ""; }} />
            </label>
          </div>
          <Reactions target="activity" id={id} list={a.reactions} onChange={reload} />
          <p className="text-xs text-hint">ایجاد: {a.created_by} · {jDateTime(a.created_at)} · منبع: {a.source_label}</p>

          {a.can_edit && (
            <div className="flex flex-wrap items-center justify-between gap-2 border-t border-line pt-3">
              {!a.done ? <>
                <Select aria-label="تعویق" value="" onChange={async (e) => { if (e.target.value) { await ui.act(`/activities/${id}/postpone`, { amount: e.target.value }); reload(); } }}>
                  <option value="">به تأخیر انداختن انجام فعالیت</option>
                  {Object.entries(types.data?.postpone ?? {}).map(([k, l]) => <option key={k} value={k}>{l}</option>)}
                </Select>
                <div className="flex flex-wrap gap-2">
                  <Button variant="secondary" onClick={saveAndNew}>ذخیره و ایجاد فعالیت دیگر</Button>
                  <Button onClick={done}><Check size={14} /> این فعالیت انجام شد</Button>
                </div>
              </> : <Button variant="outline" onClick={async () => { await ui.act(`/activities/${id}/uncomplete`); reload(); }}>برگرداندن به انجام‌نشده</Button>}
            </div>
          )}
        </div>
      )}
    </Modal>
  );
}

export function Reactions({ target, id, list, onChange }: { target: "activity" | "note"; id: string; list: { emoji: string; count: number; mine: boolean }[]; onChange: () => void }) {
  const all = ["👍", "✅", "🔥", "👏"];
  const by = Object.fromEntries((list ?? []).map((r) => [r.emoji, r]));
  return (
    <div className="flex gap-1">
      {all.map((e) => (
        <button key={e} type="button" aria-pressed={!!by[e]?.mine} aria-label={`واکنش ${e}`}
          onClick={async () => { await api("/reactions", { method: "POST", json: { target_type: target, target_id: id, emoji: e } }); onChange(); }}
          className={cn("rounded-full border px-2 py-0.5 text-xs", by[e]?.mine ? "border-brand bg-brand-soft" : "border-line")}>
          {e} {by[e] ? faDigits(by[e].count) : ""}
        </button>
      ))}
    </div>
  );
}

export function LinksLine({ a }: { a: Activity }) {
  const parts: ReactNode[] = [];
  if (a.person) parts.push(<Link key="p" href={`/people/${a.person.id}`} className="hover:text-brand">{a.person.name}</Link>);
  if (a.person?.mobile) parts.push(<a key="m" href={`tel:${a.person.mobile}`} title={faDigits(a.person.mobile)} aria-label={`تماس با ${a.person.name}`} className="hover:text-brand"><Phone size={12} /></a>);
  if (a.company) parts.push(<Link key="c" href={`/companies/${a.company.id}`} className="hover:text-brand">{a.company.name}</Link>);
  if (a.deal) parts.push(<Link key="d" href={`/deals/${a.deal.id}`} className="hover:text-brand">{a.deal.title}</Link>);
  if (a.case) parts.push(<Link key="k" href={`/cases/${a.case.id}`} className="hover:text-brand">{a.case.title}</Link>);
  if (!parts.length) return null;
  return <p className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-hint">{parts}</p>;
}

/** One activity line used in lists, My day and the item page. */
export function ActivityLine({ a, ui, showDate = true, mine }: { a: Activity; ui: ActivityUI; showDate?: boolean; /** my own list: no owner name */ mine?: boolean }) {
  return (
    <div data-testid="activity-line" data-id={a.id} className="flex flex-wrap items-start gap-2 border-b border-line py-2.5 text-sm last:border-b-0 sm:flex-nowrap">
      <input type="checkbox" checked={a.done} disabled={!a.can_edit || a.done} aria-label={`انجام ${a.title}`} className="mt-1"
        onChange={() => ui.complete(a)} />
      <TypeIcon icon={a.type?.icon} color={a.type?.color} label={a.type?.name} />
      <div className="min-w-0 flex-1">
        <button className={cn("text-right font-medium hover:text-brand", a.done && "text-hint line-through")} onClick={() => ui.openDetail(a.id)}>{a.title}</button>
        <LinksLine a={a} />
      </div>
      <div className="flex w-full flex-wrap items-center justify-between gap-x-3 gap-y-0.5 ps-12 text-xs text-hint sm:w-auto sm:shrink-0 sm:flex-col sm:items-end sm:ps-0">
        <span className={cn("flex items-center gap-1", a.overdue && "text-danger")}>{showDate && `${isoToJ(a.due_date)} `}{showDate && timeText(a)}{a.overdue && <span className="sr-only">عقب‌افتاده</span>}</span>
        <span className="flex items-center gap-1">
          {a.recurring && <Repeat size={11} aria-label="تکرارشونده" />}
          {a.chronic_delay && <Badge tone="amber">{faDigits(a.postponed_count)} تعویق</Badge>}
          {a.comments > 0 && <span className="flex items-center gap-0.5"><MessageSquare size={11} />{faDigits(a.comments)}</span>}
          {!mine && a.owner.name}
        </span>
      </div>
    </div>
  );
}
