"use client";
// Work area for a person / company profile: composer (new activity / note), planned activities and the
// done activities + notes that join the profile's timeline.
import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import HashtagChips from "@/components/activities/hashtag-chips";
import { faDigits } from "@/lib/fa";
import { jDateTime } from "@/lib/jalali";
import { useUsers } from "@/lib/pipelines";
import { Button, Card, cn, Select } from "@/components/ui";
import ActivityForm, { type Links } from "./activity-form";
import { ActivityLine, Reactions, useActivityUI } from "./activity-ui";
import TypeIcon from "./type-icon";

export function useRecordTimeline(param: string) {
  return useQuery<any>({ queryKey: ["timeline", param], queryFn: () => api(`/timeline?${param}`) });
}

export default function RecordWork({ param, links, noteTarget }: { param: string; links: Links; noteTarget: Record<string, string> }) {
  const qc = useQueryClient();
  const tl = useRecordTimeline(param);
  const ui = useActivityUI();
  const users = useUsers();
  const [tab, setTab] = useState<"activity" | "note">("activity");
  const [key, setKey] = useState(0);
  const [body, setBody] = useState("");
  const [mentions, setMentions] = useState<string[]>([]);
  const reload = () => qc.invalidateQueries({ queryKey: ["timeline", param] });
  return (
    <>
      {ui.modals}
      <Card>
        <div role="tablist" className="mb-3 flex gap-2 border-b pb-2 text-sm">
          <button role="tab" aria-selected={tab === "activity"} onClick={() => setTab("activity")} className={cn("rounded-md px-3 py-1", tab === "activity" ? "bg-brand-soft text-brand" : "text-hint")}>فعالیت جدید</button>
          <button role="tab" aria-selected={tab === "note"} onClick={() => setTab("note")} className={cn("rounded-md px-3 py-1", tab === "note" ? "bg-brand-soft text-brand" : "text-hint")}>یادداشت</button>
        </div>
        {tab === "activity" ? <ActivityForm key={key} links={links} compact onSaved={(r) => { setKey((k) => k + 1); ui.flash("فعالیت ثبت شد"); ui.refresh(r); reload(); }} /> : (
          <form className="space-y-2" onSubmit={async (e) => {
            e.preventDefault(); if (!body.trim()) return;
            await api("/notes", { method: "POST", json: { body, mentions, ...noteTarget } });
            setBody(""); setMentions([]); reload();
          }}>
            <textarea value={body} onChange={(e) => setBody(e.target.value)} rows={3} aria-label="متن یادداشت" className="w-full rounded-lg border border-line bg-field p-2 text-sm" placeholder="یادداشت بنویسید…" />
            <HashtagChips body={body} onAdd={(t) => setBody((b) => `${b.trimEnd()} #${t} `.trimStart())} />
            <div className="flex items-center gap-2">
              <Select aria-label="نام بردن از همکار" value="" onChange={(e) => { const u = (users.data ?? []).find((x) => x.id === e.target.value); if (u) { setMentions((m) => [...m, u.id]); setBody((b) => `${b} @${u.full_name} `); } }}>
                <option value="">@ نام بردن از همکار</option>
                {(users.data ?? []).filter((u) => u.is_active).map((u) => <option key={u.id} value={u.id}>{u.full_name}</option>)}
              </Select>
              <Button type="submit" className="mr-auto">ثبت یادداشت</Button>
            </div>
          </form>
        )}
      </Card>
      <Card>
        <h2 className="mb-2 font-medium">فعالیت‌های برنامه‌ریزی‌شده {tl.data ? `(${faDigits(tl.data.planned.length)})` : ""}</h2>
        {(tl.data?.planned ?? []).length === 0 ? <p className="text-sm text-hint">همه چیز در این پرونده مرتب است؛ فعالیتی برای آینده برنامه‌ریزی نشده.</p>
          : <div className="space-y-2">{tl.data.planned.map((a: any) => <ActivityLine key={a.id} a={a} ui={ui} />)}</div>}
      </Card>
    </>
  );
}

/** Done activities and notes as timeline entries ({at, node}) to merge with the audit history. */
export function workEntries(tl: any, tab: string, onChange: () => void) {
  if (!tl) return [];
  const out: { at: string; key: string; node: React.ReactNode }[] = [];
  if (tab === "all" || tab === "activities") {
    for (const a of tl.done) out.push({ at: a.done_at, key: `a${a.id}`, node: (
      <li key={`a${a.id}`} className="flex gap-2 border-r-2 border-success pr-3 text-sm">
        <TypeIcon icon={a.type?.icon} color={a.type?.color} />
        <div><p className="font-medium">{a.title}</p>{a.result && <p className="text-hint">{a.result}</p>}
          <p className="text-xs text-hint">{jDateTime(a.done_at)} · {a.owner.name}</p></div>
      </li>) });
  }
  if (tab === "all" || tab === "notes") {
    for (const n of tl.notes) out.push({ at: n.created_at, key: `n${n.id}`, node: (
      <li key={`n${n.id}`} className={cn("rounded-lg border p-2 text-sm", n.pinned ? "border-warning bg-warning-soft" : "border-line")}>
        <p className="text-xs text-hint">{n.author} · {jDateTime(n.created_at)}</p>
        <p className="whitespace-pre-wrap">{n.body}</p>
        <Reactions target="note" id={n.id} list={n.reactions} onChange={onChange} />
      </li>) });
  }
  return out;
}

