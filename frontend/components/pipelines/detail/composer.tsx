"use client";
// Composer: starts collapsed (one row of tabs + a single input); a tab or the input expands the full form in place.
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import HashtagChips from "@/components/activities/hashtag-chips";
import { Button, Card as Box, cn, Input, Select } from "@/components/ui";
import DealDocuments from "@/components/billing/deal-documents";
import { useUsers } from "@/lib/pipelines";
import ActivityForm from "@/components/activities/activity-form";
import { type ActivityUI } from "@/components/activities/activity-ui";

export default function Composer({ it, ui, onNote }: { it: any; ui: ActivityUI; onNote: () => void }) {
  const [tab, setTab] = useState<"activity" | "note" | "invoice" | null>(null);
  const [body, setBody] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [mentions, setMentions] = useState<string[]>([]);
  const [key, setKey] = useState(0);
  const users = useUsers();
  const links = { item: { id: it.id, title: it.title, kind: it.kind }, person: it.person ? { id: it.person.id, title: it.person.name } : null,
    company: it.company ? { id: it.company.id, title: it.company.name } : null };
  const close = () => { setTab(null); setBody(""); setFile(null); setMentions([]); };
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape" && tab) close(); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [tab]);
  return (
    <Box>
      <div role="tablist" className="flex gap-1 text-sm">
        <button role="tab" aria-selected={tab === "activity"} onClick={() => setTab("activity")} className={cn("rounded-lg px-3 py-1.5", tab === "activity" ? "bg-brand-soft text-brand" : "text-hint hover:bg-ov")}>فعالیت جدید</button>
        <button role="tab" aria-selected={tab === "note"} onClick={() => setTab("note")} className={cn("rounded-lg px-3 py-1.5", tab === "note" ? "bg-brand-soft text-brand" : "text-hint hover:bg-ov")}>یادداشت</button>
        {it.kind === "deal" && <button role="tab" aria-selected={tab === "invoice"} onClick={() => setTab("invoice")} className={cn("rounded-lg px-3 py-1.5", tab === "invoice" ? "bg-brand-soft text-brand" : "text-hint hover:bg-ov")}>فاکتور / پیش‌فاکتور</button>}
        {!tab && <Input placeholder="چه کاری باید انجام شود؟" onFocus={() => setTab("activity")} className="mr-1 flex-1 py-1.5 text-sm" aria-label="چه کاری باید انجام شود؟" />}
      </div>
      <div className={cn("grid transition-[grid-template-rows] duration-200", tab ? "grid-rows-[1fr] mt-3" : "grid-rows-[0fr]")}>
        <div className="overflow-hidden">
          {tab === "activity" && <ActivityForm key={key} links={links} compact onSaved={(r) => { setKey((k) => k + 1); ui.flash("فعالیت ثبت شد"); onNote(); ui.refresh(r); close(); }} onCancel={close} />}
          {tab === "note" && (
            <form className="space-y-2" onSubmit={async (e) => {
              e.preventDefault();
              if (!body.trim()) return;
              const n = await api("/notes", { method: "POST", json: { body, item_id: it.id, person_id: it.person?.id ?? null, mentions } });
              if (file) {
                const fd = new FormData(); fd.append("target_type", "note"); fd.append("target_id", n.id); fd.append("file", file);
                await api("/attachments", { method: "POST", body: fd });
              }
              close(); onNote();
            }}>
              <textarea value={body} onChange={(e) => setBody(e.target.value)} rows={3} autoFocus aria-label="متن یادداشت" placeholder="یادداشت بنویسید… (#برچسب و @همکار)" className="w-full rounded-lg border border-line bg-field p-2 text-sm" />
              <HashtagChips body={body} onAdd={(t) => setBody((b) => `${b.trimEnd()} #${t} `.trimStart())} />
              <div className="flex flex-wrap items-center gap-2 text-sm">
                <Select aria-label="نام بردن از همکار" value="" onChange={(e) => { const u = (users.data ?? []).find((x) => x.id === e.target.value); if (u) { setMentions((m) => [...m, u.id]); setBody((b) => `${b} @${u.full_name} `); } }}>
                  <option value="">@ نام بردن از همکار</option>
                  {(users.data ?? []).filter((u) => u.is_active).map((u) => <option key={u.id} value={u.id}>{u.full_name}</option>)}
                </Select>
                <input type="file" aria-label="پیوست" onChange={(e) => setFile(e.target.files?.[0] ?? null)} className="text-xs" />
                <Button type="button" variant="ghost" onClick={close}>انصراف</Button>
                <Button type="submit" className="mr-auto">ثبت یادداشت</Button>
              </div>
            </form>
          )}
          {tab === "invoice" && <DealDocuments it={it} onChanged={() => { onNote(); ui.refresh(); }} />}
        </div>
      </div>
    </Box>
  );
}
