"use client";
// Activity form (SPEC 5.2.1): type icons, title, done / needs result, Jalali date, time or «ساعت مشخص نیست»,
// duration, reminders, owner, related person / company / deal / case, recurrence, description with canned
// notes and @mention. Beside it, the selected owner's day so clashes are visible (the draft shows as a block).
import { useEffect, useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Check, ChevronLeft, ChevronRight, Plus, X } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import { faDigits, toAsciiDigits } from "@/lib/fa";
import { jalaliToIso } from "@/lib/jalali";
import { addDays, DAY_CODES, dayLabel, isoToJ, todayIso, useActivityTypes, useCanned, type Activity } from "@/lib/activities";
import { useUsers } from "@/lib/pipelines";
import { Button, cn, Input, Label, Select } from "@/components/ui";
import TypeIcon from "./type-icon";
import { ToggleChip } from "@/components/ui/toggle-chip";

export type Links = { person?: Ref | null; company?: Ref | null; item?: Ref | null };
type Ref = { id: string; title: string; kind?: string };

export function DateField({ value, onChange, id }: { value: string; onChange: (iso: string) => void; id?: string }) {
  const [txt, setTxt] = useState(isoToJ(value));
  useEffect(() => setTxt(isoToJ(value)), [value]);
  function commit(v: string) {
    const a = toAsciiDigits(v).trim();
    if (/^1[34]\d\d[/-]\d{1,2}[/-]\d{1,2}$/.test(a)) onChange(jalaliToIso(a)); else setTxt(isoToJ(value));
  }
  return (
    <div className="flex items-center gap-1">
      <Button type="button" variant="ghost" className="px-1" aria-label="روز قبل" onClick={() => onChange(addDays(value, -1))}><ChevronRight size={16} /></Button>
      <Input id={id} value={txt} onChange={(e) => setTxt(e.target.value)} onBlur={(e) => commit(e.target.value)}
        onKeyDown={(e) => e.key === "Enter" && (e.preventDefault(), commit((e.target as HTMLInputElement).value))}
        className="ltr w-32 text-center" aria-label="تاریخ" />
      <Button type="button" variant="ghost" className="px-1" aria-label="روز بعد" onClick={() => onChange(addDays(value, 1))}><ChevronLeft size={16} /></Button>
    </div>
  );
}

/** Search picker on top of the global search (person / company / deal / case). */
export function RefPicker({ kind, label, value, onChange }: { kind: "person" | "company" | "deal" | "case"; label: string; value?: Ref | null; onChange: (r: Ref | null) => void }) {
  const [q, setQ] = useState("");
  const [hits, setHits] = useState<any[]>([]);
  useEffect(() => {
    if (q.trim().length < 2) { setHits([]); return; }
    const t = setTimeout(() => api(`/search?q=${encodeURIComponent(q)}`).then((r) => setHits(r[kind] ?? [])).catch(() => setHits([])), 200);
    return () => clearTimeout(t);
  }, [q, kind]);
  if (value) {
    return (
      <span className="inline-flex items-center gap-1 rounded-full bg-brand-soft px-2 py-1 text-xs text-brand">
        {label}: {value.title}
        <button type="button" aria-label={`حذف ${label}`} onClick={() => onChange(null)}><X size={12} /></button>
      </span>
    );
  }
  return (
    <div className="relative">
      <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder={label} aria-label={label} className="py-1 text-xs" />
      {hits.length > 0 && (
        <ul className="absolute z-50 mt-1 max-h-48 w-64 overflow-y-auto rounded-lg border bg-card p-1 text-sm shadow-lg ">
          {hits.map((h) => (
            <li key={h.id}><button type="button" className="w-full rounded p-1.5 text-right hover:bg-ov"
              onClick={() => { onChange({ id: h.id, title: h.title, kind }); setQ(""); setHits([]); }}>
              {h.title} <span className="text-xs text-hint">{h.subtitle}</span>
            </button></li>
          ))}
        </ul>
      )}
    </div>
  );
}

const REMINDERS = [[0, "سر وقت"], [5, "۵ دقیقه قبل"], [15, "۱۵ دقیقه قبل"], [30, "۳۰ دقیقه قبل"], [60, "یک ساعت قبل"], [1440, "یک روز قبل"]] as const;

type Rec = { on: boolean; freq: "DAILY" | "WEEKLY" | "MONTHLY"; interval: number; days: string[]; monthday: number; end: "none" | "until" | "count"; until: string; count: number };

function buildRule(r: Rec, date: string): string | null {
  if (!r.on) return null;
  const parts = [`FREQ=${r.freq}`];
  if (r.interval > 1) parts.push(`INTERVAL=${r.interval}`);
  if (r.freq === "WEEKLY") parts.push(`BYDAY=${(r.days.length ? r.days : [DAY_CODES[(new Date(date).getDay() + 1) % 7][0]]).join(",")}`);
  if (r.freq === "MONTHLY") parts.push(`BYMONTHDAY=${r.monthday}`);
  if (r.end === "until") parts.push(`UNTIL=${r.until}`);
  if (r.end === "count") parts.push(`COUNT=${r.count}`);
  return parts.join(";");
}

function parseRule(s: string | null | undefined, date: string): Rec {
  const base: Rec = { on: false, freq: "WEEKLY", interval: 1, days: [], monthday: Number(isoToJ(date, false).split("/")[2]), end: "none", until: addDays(date, 30), count: 5 };
  if (!s) return base;
  const p = Object.fromEntries(s.split(";").map((x) => x.split("=")));
  return { ...base, on: true, freq: p.FREQ, interval: Number(p.INTERVAL || 1), days: p.BYDAY ? p.BYDAY.split(",") : [],
    monthday: Number(p.BYMONTHDAY || base.monthday), end: p.UNTIL ? "until" : p.COUNT ? "count" : "none",
    until: p.UNTIL ? p.UNTIL : base.until, count: Number(p.COUNT || 5) };
}

export default function ActivityForm({ activity, links, onSaved, onCancel, compact }: {
  activity?: any; links?: Links; onSaved: (res: any) => void; onCancel?: () => void; compact?: boolean;
}) {
  const types = useActivityTypes();
  const users = useUsers();
  const canned = useCanned();
  const me = useQuery<any>({ queryKey: ["me"], queryFn: () => api("/auth/me") });
  const editing = !!activity?.id;
  const [typeId, setTypeId] = useState<string>(activity?.type_id ?? "");
  const [title, setTitle] = useState(activity?.title ?? "");
  const [titleTouched, setTitleTouched] = useState(editing);
  const [done, setDone] = useState(false);
  const [needsResult, setNeedsResult] = useState<boolean>(activity?.requires_result ?? false);
  const [date, setDate] = useState<string>(activity?.due_date ?? todayIso());
  const [time, setTime] = useState<string>(activity?.due_time ?? "");
  const [noTime, setNoTime] = useState<boolean>(editing ? !activity?.due_time : false);
  const [duration, setDuration] = useState<number | "">(activity?.duration_min ?? "");
  const [reminders, setReminders] = useState<{ offset_min: number; channel: string }[]>(activity?.reminders ?? []);
  const [owner, setOwner] = useState<string>(activity?.owner_id ?? "");
  const [person, setPerson] = useState<Ref | null>(activity?.person ? { id: activity.person.id, title: activity.person.name } : links?.person ?? null);
  const [company, setCompany] = useState<Ref | null>(activity?.company ? { id: activity.company.id, title: activity.company.name } : links?.company ?? null);
  const [deal, setDeal] = useState<Ref | null>(activity?.deal ?? (links?.item?.kind === "deal" ? links.item : null));
  const [kase, setKase] = useState<Ref | null>(activity?.case ?? (links?.item?.kind === "case" ? links.item : null));
  const [desc, setDesc] = useState(activity?.description ?? "");
  const [result, setResult] = useState("");
  const [mentions, setMentions] = useState<string[]>([]);
  const [rec, setRec] = useState<Rec>(parseRule(activity?.recurrence_rule, activity?.due_date ?? todayIso()));
  const [scope, setScope] = useState("this");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);

  const visibleTypes = (types.data?.types ?? []).filter((t: any) => t.show_in_form !== false);
  const t = visibleTypes.find((x) => x.id === typeId);
  useEffect(() => { if (!typeId && visibleTypes.length) setTypeId(visibleTypes[0].id); }, [visibleTypes, typeId]);
  useEffect(() => { if (!owner && me.data) setOwner(me.data.id); }, [me.data, owner]);
  useEffect(() => {
    if (!t) return;
    if (!titleTouched) setTitle(t.name);
    if (!editing && duration === "") setDuration(t.default_duration_min);
  }, [typeId]); // eslint-disable-line react-hooks/exhaustive-deps

  const [again, setAgain] = useState(false);

  async function submit(e: React.FormEvent, createAnother = false) {
    e.preventDefault();
    setAgain(createAnother);
    setErr("");
    if (done && needsResult && !result.trim()) { setErr("برای بستن این فعالیت نتیجه را بنویسید"); return; }
    const body: any = {
      type_id: typeId, title, description: desc || null, due_date: date, due_time: noTime ? null : (toAsciiDigits(time) || null),
      duration_min: duration === "" ? null : Number(duration), owner_id: owner || null, requires_result: needsResult,
      person_id: person?.id ?? null, company_id: company?.id ?? null,
      item_id: deal?.id ?? kase?.id ?? null, extra_item_ids: deal && kase ? [kase.id] : [],
      recurrence_rule: buildRule(rec, date),
    };
    setBusy(true);
    try {
      let res;
      if (editing) {
        const { type_id, ...rest } = body;
        res = await api(`/activities/${activity.id}`, { method: "PATCH", json: { data: { type_id, ...rest }, scope, reminders } });
      } else {
        res = await api("/activities", { method: "POST", json: { ...body, done, result: done ? result : null, reminders, mentions } });
      }
      if (createAnother && !editing) {
        setTitle(""); setTitleTouched(false); setDone(false); setResult(""); setDesc(""); setReminders([]); setMentions([]);
        onSaved({ ...res, __keepOpen: true });
      } else {
        onSaved(res);
      }
    } catch (e2) { setErr((e2 as ApiError).message); } finally { setBusy(false); }
  }

  const draft = { title: title || t?.name || "", time: noTime ? null : time, duration: Number(duration || 0) };
  return (
    <form onSubmit={submit} className={cn("grid gap-5", !compact && "lg:grid-cols-[1fr_15rem]")} aria-label="فرم فعالیت">
      <div className="space-y-4">
        <div className="flex flex-wrap gap-1.5 border-b border-line pb-3" role="radiogroup" aria-label="نوع فعالیت">
          {visibleTypes.map((x) => (
            <button key={x.id} type="button" role="radio" aria-checked={x.id === typeId} title={x.name} aria-label={x.name}
              onClick={() => setTypeId(x.id)}
              className={cn("flex h-10 w-10 items-center justify-center rounded-lg border transition",
                x.id === typeId ? "border-brand bg-brand text-on-accent shadow-sm" : "border-line bg-card2 text-hint hover:border-brand/40 hover:bg-ov hover:text-text")}>
              <TypeIcon icon={x.icon} color={x.id === typeId ? undefined : x.color} size={18} />
            </button>
          ))}
        </div>

        <Input value={title} onChange={(e) => { setTitle(e.target.value); setTitleTouched(true); }} placeholder="عنوان فعالیت" aria-label="عنوان فعالیت" required
          className="rounded-none border-0 border-b border-line bg-transparent px-0 text-base font-bold focus-visible:border-brand" />

        <div className="space-y-2">
          <label className="flex items-center justify-between text-sm">
            <span>این فعالیت انجام شده</span>
            <input type="checkbox" className="h-4 w-4 accent-success" checked={done} disabled={editing} onChange={(e) => setDone(e.target.checked)} />
          </label>
          <label className="flex items-center justify-between text-sm">
            <span>این فعالیت نیاز به توضیح دارد</span>
            <input type="checkbox" className="h-4 w-4 accent-brand" checked={needsResult} onChange={(e) => setNeedsResult(e.target.checked)} />
          </label>
        </div>

        <div className="rounded-xl border border-line bg-card2 p-1">
          <div className="flex flex-wrap items-center gap-2 border-b border-line px-2 py-1.5">
            {(canned.data ?? []).length > 0 && (
              <Select aria-label="یادداشت‌های آماده" value="" className="py-1 text-xs" onChange={(e) => { const c = canned.data!.find((x) => x.id === e.target.value); if (c) setDesc((d: string) => (d ? d + "\n" : "") + c.body); }}>
                <option value="">یادداشت‌های آماده</option>
                {canned.data!.map((c) => <option key={c.id} value={c.id}>{c.title}</option>)}
              </Select>
            )}
            {!editing && (
              <Select aria-label="نام بردن از همکار" value="" className="py-1 text-xs" onChange={(e) => {
                const u = (users.data ?? []).find((x) => x.id === e.target.value);
                if (u) { setMentions((m) => Array.from(new Set([...m, u.id]))); setDesc((d: string) => `${d}${d && !d.endsWith(" ") ? " " : ""}@${u.full_name} `); }
              }}>
                <option value="">@ نام بردن از همکار</option>
                {(users.data ?? []).filter((u) => u.is_active).map((u) => <option key={u.id} value={u.id}>{u.full_name}</option>)}
              </Select>
            )}
          </div>
          <textarea value={desc} onChange={(e) => setDesc(e.target.value)} rows={5} placeholder="توضیحات فعالیت را بنویسید…" aria-label="توضیحات"
            className="w-full resize-none rounded-lg border-0 bg-transparent p-2.5 text-sm focus-visible:outline-none" />
        </div>
        {done && <textarea value={result} onChange={(e) => setResult(e.target.value)} rows={2} placeholder="نتیجه" aria-label="نتیجه" className="w-full rounded-lg border border-line bg-field p-2 text-sm" />}

        <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
          <div>
            <Label>تاریخ</Label>
            <div className="rounded-lg border border-line bg-card2 px-2 py-1.5"><DateField value={date} onChange={setDate} /></div>
          </div>
          <div>
            <Label htmlFor="act-time">ساعت</Label>
            {noTime ? (
              <button type="button" onClick={() => setNoTime(false)} className="min-h-10 w-full rounded-lg border border-line bg-card2 px-2 text-xs text-hint">ساعت مشخص نیست</button>
            ) : (
              <Input id="act-time" type="time" value={time} onChange={(e) => setTime(e.target.value)} className="ltr bg-card2 text-center" />
            )}
          </div>
          <div>
            <Label htmlFor="act-dur">مدت انجام فعالیت (دقیقه)</Label>
            <Input id="act-dur" inputMode="numeric" value={duration === "" ? "" : faDigits(duration)} className="bg-card2 text-center"
              onChange={(e) => { const v = toAsciiDigits(e.target.value).replace(/\D/g, ""); setDuration(v === "" ? "" : Number(v)); }} />
          </div>
          <div className="flex items-end">
            <button type="button" className="flex min-h-10 w-full items-center justify-center gap-1 rounded-lg border border-dashed border-brand/50 text-sm font-bold text-brand hover:bg-brand-soft"
              onClick={() => setReminders([...reminders, { offset_min: 15, channel: "inapp" }])}><Plus size={14} /> افزودن یادآور</button>
          </div>
        </div>
        {!noTime && <label className="flex items-center gap-1.5 text-xs text-hint"><input type="checkbox" checked={noTime} onChange={(e) => setNoTime(e.target.checked)} /> ساعت مشخص نیست</label>}

        {reminders.length > 0 && (
          <div className="space-y-1 rounded-xl border border-line bg-ov4 p-2">
            {reminders.map((r, i) => (
              <div key={i} className="flex items-center gap-2 text-sm">
                <Select value={r.offset_min} aria-label="زمان یادآور" onChange={(e) => setReminders(reminders.map((x, j) => j === i ? { ...x, offset_min: Number(e.target.value) } : x))}>
                  {REMINDERS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
                </Select>
                <Select value={r.channel} aria-label="کانال یادآور" onChange={(e) => setReminders(reminders.map((x, j) => j === i ? { ...x, channel: e.target.value } : x))}>
                  {Object.entries(types.data?.channels ?? { inapp: "داخل نرم‌افزار" }).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
                </Select>
                <button type="button" aria-label="حذف یادآور" className="rounded-full p-1 text-hint hover:bg-ov hover:text-danger" onClick={() => setReminders(reminders.filter((_, j) => j !== i))}><X size={14} /></button>
              </div>
            ))}
          </div>
        )}

        <div className="flex flex-wrap items-center gap-2">
          <Label htmlFor="act-owner">مسئول</Label>
          <Select id="act-owner" value={owner} onChange={(e) => setOwner(e.target.value)}>
            {(users.data ?? []).filter((u) => u.is_active).map((u) => <option key={u.id} value={u.id}>{u.full_name}</option>)}
          </Select>
        </div>

        <div>
          <p className="mb-1 text-xs font-bold text-hint">این فعالیت مرتبط است با</p>
          <div className="flex flex-wrap gap-2">
            <RefPicker kind="person" label="شخص" value={person} onChange={setPerson} />
            <RefPicker kind="company" label="شرکت" value={company} onChange={setCompany} />
            <RefPicker kind="deal" label="معامله" value={deal} onChange={setDeal} />
            <RefPicker kind="case" label="کارت" value={kase} onChange={setKase} />
          </div>
        </div>

        <div className="rounded-xl border border-line p-2 text-sm">
          <label className="flex items-center gap-1.5 font-bold"><input type="checkbox" className="h-4 w-4 accent-brand" checked={rec.on} onChange={(e) => setRec({ ...rec, on: e.target.checked })} /> می‌خواهم این فعالیت تکرار شود</label>
          {rec.on && (
            <div className="mt-2 flex flex-wrap items-center gap-2">
              <span>هر</span>
              <Input className="w-14" value={faDigits(rec.interval)} aria-label="فاصله تکرار" onChange={(e) => setRec({ ...rec, interval: Math.max(1, Number(toAsciiDigits(e.target.value).replace(/\D/g, "")) || 1) })} />
              <Select value={rec.freq} aria-label="واحد تکرار" onChange={(e) => setRec({ ...rec, freq: e.target.value as Rec["freq"] })}>
                <option value="DAILY">روز</option><option value="WEEKLY">هفته</option><option value="MONTHLY">ماه</option>
              </Select>
              {rec.freq === "WEEKLY" && DAY_CODES.map(([c, l]) => (
                <label key={c} className="flex items-center gap-0.5 text-xs"><input type="checkbox" checked={rec.days.includes(c)}
                  onChange={(e) => setRec({ ...rec, days: e.target.checked ? [...rec.days, c] : rec.days.filter((d) => d !== c) })} />{l}</label>
              ))}
              {rec.freq === "MONTHLY" && <>روز <Input className="w-14" aria-label="روز ماه" value={faDigits(rec.monthday)} onChange={(e) => setRec({ ...rec, monthday: Math.min(31, Math.max(1, Number(toAsciiDigits(e.target.value).replace(/\D/g, "")) || 1)) })} /> ماه</>}
              <Select value={rec.end} aria-label="پایان تکرار" onChange={(e) => setRec({ ...rec, end: e.target.value as Rec["end"] })}>
                <option value="none">بدون پایان</option><option value="until">تا تاریخ</option><option value="count">تعداد دفعات</option>
              </Select>
              {rec.end === "until" && <DateField value={rec.until} onChange={(v) => setRec({ ...rec, until: v })} />}
              {rec.end === "count" && <Input className="w-16" aria-label="تعداد دفعات" value={faDigits(rec.count)} onChange={(e) => setRec({ ...rec, count: Math.max(1, Number(toAsciiDigits(e.target.value).replace(/\D/g, "")) || 1) })} />}
            </div>
          )}
        </div>

        {editing && activity?.recurring && (
          <div className="flex items-center gap-3 text-sm">
            <span>اعمال تغییرات روی</span>
            <label className="flex items-center gap-1"><input type="radio" name="scope" checked={scope === "this"} onChange={() => setScope("this")} /> فقط همین</label>
            <label className="flex items-center gap-1"><input type="radio" name="scope" checked={scope === "following"} onChange={() => setScope("following")} /> این و بعدی‌ها</label>
          </div>
        )}
        {err && <p role="alert" className="text-sm text-danger">{err}</p>}

        <div className="sticky bottom-0 -mx-1 flex flex-wrap justify-end gap-2 border-t border-line bg-card px-1 pt-3">
          {onCancel && <Button type="button" variant="outline" className="rounded-full border-danger-solid/40 text-danger hover:bg-danger-soft" onClick={onCancel}>انصراف</Button>}
          {!editing && (
            <Button type="button" variant="outline" className="rounded-full border-success-solid/40 text-success hover:bg-success-soft" disabled={busy || !typeId}
              onClick={(e) => submit(e as any, true)}>ذخیره و ایجاد فعالیت دیگر</Button>
          )}
          <Button type="submit" className="rounded-full bg-success-solid px-6 text-on-solid hover:brightness-110" disabled={busy || !typeId}>ذخیره</Button>
        </div>
      </div>
      {!compact && <OwnerDay owner={owner} date={date} setDate={setDate} draft={draft} skipId={activity?.id} />}
    </form>
  );
}

const PX_PER_HOUR = 48;

/** Lay same-day blocks out like a real calendar: events that overlap in time sit in side-by-side
    columns instead of stacking on top of each other (the old bug this replaces). */
function layoutColumns<T extends { due_time: string; duration_min: number }>(blocks: T[], mins: (s: string) => number) {
  const sorted = [...blocks].sort((a, b) => mins(a.due_time) - mins(b.due_time));
  const end = (b: T) => mins(b.due_time) + Math.max(b.duration_min, 15);

  // group into clusters of mutually-overlapping blocks
  const clusters: T[][] = [];
  let cur: T[] = []; let curEnd = -1;
  for (const b of sorted) {
    if (cur.length && mins(b.due_time) >= curEnd) { clusters.push(cur); cur = []; curEnd = -1; }
    cur.push(b); curEnd = Math.max(curEnd, end(b));
  }
  if (cur.length) clusters.push(cur);

  const placed = new Map<T, { col: number; cols: number }>();
  for (const cluster of clusters) {
    const colEnds: number[] = [];
    const cols: number[] = [];
    for (const b of cluster) {
      let col = colEnds.findIndex((e) => e <= mins(b.due_time));
      if (col === -1) { col = colEnds.length; colEnds.push(0); }
      colEnds[col] = end(b);
      cols.push(col);
    }
    const total = colEnds.length;
    cluster.forEach((b, i) => placed.set(b, { col: cols[i], cols: total }));
  }
  return placed;
}

/** Day calendar of the selected owner beside the form. */
function OwnerDay({ owner, date, setDate, draft, skipId }: { owner: string; date: string; setDate: (d: string) => void; draft: { title: string; time: string | null; duration: number }; skipId?: string }) {
  const q = useQuery<{ rows: Activity[] }>({
    queryKey: ["act-cal", owner, date, date], enabled: !!owner,
    queryFn: () => api(`/activities-calendar?start=${date}&end=${date}&owner_id=${owner}`),
  });
  const rows = (q.data?.rows ?? []).filter((a) => a.id !== skipId);
  const hours = Array.from({ length: 14 }, (_, i) => i + 8);
  const mins = (s: string) => Number(s.slice(0, 2)) * 60 + Number(s.slice(3, 5));
  const clash = (a: Activity) => draft.time && a.due_time && Math.abs(mins(a.due_time) - mins(draft.time)) < Math.max(draft.duration, a.duration_min, 15);
  const blocks = useMemo(() => [...rows.filter((r) => r.due_time).map((r) => ({ ...r, draft: false })),
    ...(draft.time ? [{ id: "draft", title: draft.title, due_time: draft.time, duration_min: draft.duration, draft: true }] : [])], [rows, draft]);
  const layout = useMemo(() => layoutColumns(blocks as any, mins), [blocks]);
  const dayHeight = hours.length * PX_PER_HOUR;

  return (
    <aside className="rounded-xl border border-line bg-card2 p-3 text-xs" aria-label="تقویم روز مسئول">
      <div className="mb-3 flex items-center justify-between">
        <button type="button" aria-label="روز قبل" className="rounded-full p-1 hover:bg-ov" onClick={() => setDate(addDays(date, -1))}><ChevronRight size={14} /></button>
        <span className="text-[13px] font-extrabold">{dayLabel(date)}</span>
        <button type="button" aria-label="روز بعد" className="rounded-full p-1 hover:bg-ov" onClick={() => setDate(addDays(date, 1))}><ChevronLeft size={14} /></button>
      </div>
      {rows.filter((r) => !r.due_time).length > 0 && (
        <div className="mb-2 space-y-1">
          {rows.filter((r) => !r.due_time).map((r) => (
            <p key={r.id} className="truncate rounded-lg bg-ov px-2 py-1 font-medium">{r.title} <span className="text-hint">(بدون ساعت)</span></p>
          ))}
        </div>
      )}
      {(() => {
        const MIN_COL = 68; // px - narrower than this and the time/title stop being readable
        const maxCols = Math.max(1, ...blocks.map((b: any) => layout.get(b)?.cols ?? 1));
        const trackWidth = maxCols * MIN_COL;
        return (
          <div className="overflow-x-auto overflow-y-hidden rounded-lg">
            <div className="relative mr-10" style={{ height: dayHeight, width: trackWidth, minWidth: "100%" }}>
              <div className="pointer-events-none absolute inset-y-0 right-0 border-r border-line" />
              {hours.map((h, i) => (
                <div key={h} className="absolute inset-x-0 border-t border-line/60" style={{ top: i * PX_PER_HOUR }}>
                  <span className="absolute -top-2 -right-10 w-9 text-left text-[10px] text-hint">{faDigits(h)}:۰۰</span>
                </div>
              ))}
              {blocks.map((b: any) => {
                const top = ((mins(b.due_time) - 8 * 60) / 60) * PX_PER_HOUR;
                if (top < -8 || top > dayHeight) return null;
                const { col, cols } = layout.get(b) ?? { col: 0, cols: 1 };
                const colWidth = trackWidth / cols;
                const isClash = !b.draft && clash(b);
                return (
                  <div key={b.id} data-testid={b.draft ? "draft-block" : undefined} title={`${b.due_time} ${b.title}`}
                    className={cn("absolute overflow-hidden rounded-lg px-1.5 py-0.5 shadow-sm ring-1 ring-inset transition",
                      b.draft ? "z-10 border-2 border-dashed border-brand bg-brand-soft text-brand ring-0" :
                      isClash ? "bg-danger-soft text-danger ring-danger-solid/20" : "bg-info-soft text-info ring-info/20")}
                    style={{ top, height: Math.max((b.duration_min / 60) * PX_PER_HOUR, 18), right: col * colWidth + (col ? 2 : 0), width: colWidth - 2 }}>
                    <p className="truncate text-[10.5px] font-bold leading-tight"><bdi dir="ltr">{faDigits(b.due_time)}</bdi></p>
                    <p className="truncate text-[10.5px] leading-tight">{b.title}</p>
                  </div>
                );
              })}
            </div>
          </div>
        );
      })()}
    </aside>
  );
}
