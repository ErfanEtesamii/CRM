"use client";
// Deal / case detail page (SPEC 4.4): header with won / lost / close, clickable stage bar, info column on the
// right, composer + planned activities + timeline on the left. Split into focused sub-components under
// ./detail/* (none above ~200 lines); this file only wires state and queries together.
import { useRouter } from "next/navigation";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ApiError } from "@/lib/api";
import { jDateTime } from "@/lib/jalali";
import { Button, Empty, ListSkeleton, Modal, Select, useFlash, useToast } from "@/components/ui";
import { KIND, useLookup, useUsers, type Kind } from "@/lib/pipelines";
import { useActivityUI } from "@/components/activities/activity-ui";
import { useState } from "react";

import ItemHeader from "./detail/item-header";
import StageBar from "./detail/stage-bar";
import InfoPanel from "./detail/info-panel";
import PersonCompanyCard from "./detail/person-company-card";
import PaymentsPanel from "@/components/billing/payments-panel";
import { Card as Box } from "@/components/ui";
import ClubCard from "./detail/club-card";
import ShipmentCard from "./detail/shipment-card";
import OpportunityProfile from "./detail/opportunity-profile";
import CustomFieldsCard from "./detail/custom-fields-card";
import InvolvedPeople from "./detail/involved-people";
import LinkedItems from "./detail/linked-items";
import Composer from "./detail/composer";
import PlannedActivities from "./detail/planned-activities";
import TimelineSection from "./detail/timeline";
import { LinesEditor, MovePipeline } from "./detail/modals";
import SendDialog from "@/components/sms/send-dialog";

export default function ItemDetail({ id }: { id: string }) {
  const router = useRouter();
  const qc = useQueryClient();
  const d = useQuery({ queryKey: ["item", id], queryFn: () => api(`/items/${id}`) });
  const hist = useQuery({ queryKey: ["item", id, "history"], queryFn: () => api(`/items/${id}/history`), enabled: !!d.data });
  const tl = useQuery<any>({ queryKey: ["timeline", id], queryFn: () => api(`/timeline?item_id=${id}`), enabled: !!d.data });
  const ui = useActivityUI(() => { qc.invalidateQueries({ queryKey: ["item", id] }); });
  const users = useUsers();
  const tags = useLookup("tags");
  const sources = useLookup("sources");
  const reasons = useLookup("lost-reasons");
  const toasts = useToast(); const flash = useFlash();
  const setToast = (v: { text: string; reload?: boolean } | null) => { if (!v) return; if (v.reload) toasts.error(v.text, { label: "بارگذاری دوباره", run: () => refresh() }); else flash(v.text); };
  const [lostOpen, setLostOpen] = useState(false);
  const [planned, setPlanned] = useState<any[] | null>(null);
  const [linesOpen, setLinesOpen] = useState(false);
  const [moveOpen, setMoveOpen] = useState<"" | "move" | "convert">("");
  const [tab, setTab] = useState("all");
  const [asc, setAsc] = useState(false);
  const [smsOpen, setSmsOpen] = useState(false);

  const refresh = () => { qc.invalidateQueries({ queryKey: ["item", id] }); };
  const it = d.data;
  function fail(e: unknown) {
    const err = e as ApiError;
    setToast({ text: err.message, reload: err.detail?.code === "stale" });
  }
  async function call(path: string, json: any = {}, method = "POST") {
    try { await api(`/items/${id}${path}`, { method, json }); refresh(); return true; } catch (e) { fail(e); return false; }
  }
  const patch = (data: any) => call("", { version: it.version, data }, "PATCH");

  async function won(action?: string) {
    try {
      await api(`/items/${id}/won`, { method: "POST", json: { version: it.version, planned_action: action } });
      setPlanned(null); refresh(); setToast({ text: "معامله موفق شد 🎉" });
    } catch (e) {
      const err = e as ApiError;
      if (err.detail?.code === "planned_activities") setPlanned(err.detail.planned); else fail(e);
    }
  }
  async function remove() {
    if (!confirm(`«${it.title}» حذف شود؟`)) return;
    if (await call("", {}, "DELETE")) router.push(KIND[it.kind as Kind].base);
  }

  if (d.error) return <Empty title="پیدا نشد" hint={(d.error as Error).message} />;
  if (!it) return <ListSkeleton rows={6} />;
  const kind: Kind = it.kind;
  const stages = it.pipeline.stages;
  const curIdx = stages.findIndex((s: any) => s.id === it.stage_id);
  const isOpen = it.status === "open";

  let timeline: any[] = [
    ...(tab === "all" || tab === "changes" ? (hist.data ?? []) : []),
    ...(tab === "all" || tab === "activities" ? (tl.data?.done ?? []).map((a: any) => ({ type: "activity", at: a.done_at, a })) : []),
    ...(tab === "all" || tab === "notes" ? (tl.data?.notes ?? []).map((n: any) => ({ type: "note", at: n.created_at, n })) : []),
    ...(tab === "attachments" ? (tl.data?.notes ?? []).flatMap((n: any) => n.attachments.map((f: any) => ({ type: "file", at: n.created_at, f, n }))) : []),
  ].sort((x, y) => (x.n?.pinned ? 1 : 0) === (y.n?.pinned ? 1 : 0) ? (y.at > x.at ? 1 : -1) : (y.n?.pinned ? 1 : -1));
  if (asc) timeline = [...timeline].reverse();

  return (
    <div className="space-y-4">
      {ui.modals}
      {smsOpen && it.person && <SendDialog open onClose={() => setSmsOpen(false)} itemId={id} person={{ id: it.person.id, title: it.person.name ?? it.person.display_name ?? "مشتری" }} />}
      <ItemHeader
        it={it} id={id} kind={kind} isOpen={isOpen}
        onSaveTitle={(title) => patch({ title })}
        onWon={() => won()}
        onLost={() => setLostOpen(true)}
        onCloseCase={() => call("/close", { version: it.version })}
        onReopen={() => call("/reopen", { version: it.version })}
        onPin={() => call("/pin")}
        onDuplicate={async () => { try { const r = await api(`/items/${id}/duplicate`, { method: "POST" }); router.push(`${KIND[kind].base}/${r.id}`); } catch (e) { fail(e); } }}
        onMove={() => setMoveOpen("move")}
        onConvert={() => setMoveOpen("convert")}
        onDelete={remove}
      />
      <StageBar stages={stages} curIdx={curIdx} currentStageId={it.stage_id} isOpen={isOpen} canEdit={it.can.edit} onMove={(stageId) => call("/move", { stage_id: stageId, version: it.version })} />

      <div className="grid gap-4 lg:grid-cols-[22rem_minmax(0,1fr)]">
        {/* right column: every card gets the same visible frame */}
        <div className="space-y-4 [&>*]:border-ov12 [&>*]:border-t-4 [&>*]:border-t-brand [&>*]:shadow-md">
          <InfoPanel it={it} kind={kind} tags={tags.data ?? []} sources={sources.data ?? []} users={users.data ?? []} patch={patch} onOpenLines={() => setLinesOpen(true)} />
          <PersonCompanyCard it={it} patch={patch} />
          {it.person && <Box><Button variant="outline" className="w-full" onClick={() => setSmsOpen(true)}>ارسال پیامک به مشتری</Button></Box>}
          {kind === "deal" && <Box><PaymentsPanel it={it} onChanged={refresh} /></Box>}
          {kind === "deal" && it.person && <ClubCard itemId={id} personId={it.person.id} />}
          {kind === "deal" && <ShipmentCard itemId={id} canEdit={it.can.edit} />}
          <OpportunityProfile id={id} profile={it.profile} />
          <CustomFieldsCard kind={kind} values={it.custom} canCreate={it.can.create_field} onSave={(c) => patch({ custom: c })} />
          <InvolvedPeople kind={kind} people={it.people} onAdd={(pid, role) => call("/people", { person_id: pid, role })} onRemove={(pid) => call(`/people/${pid}`, undefined, "DELETE")} />
          <LinkedItems kind={kind} links={it.links} onAdd={(oid) => call("/links", { linked_item_id: oid })} onRemove={(linkId) => call(`/links/${linkId}`, undefined, "DELETE")} />
        </div>
        {/* left column */}
        <div className="space-y-4">
          <Composer it={it} ui={ui} onNote={() => qc.invalidateQueries({ queryKey: ["timeline", id] })} />
          <PlannedActivities planned={tl.data?.planned ?? []} isOpen={isOpen} ui={ui} />
          <TimelineSection tab={tab} setTab={setTab} asc={asc} setAsc={setAsc} items={timeline} allItems={hist.data ?? []} ui={ui} onChange={() => qc.invalidateQueries({ queryKey: ["timeline", id] })} />
        </div>
      </div>

      <Modal open={lostOpen} onClose={() => setLostOpen(false)} title="ناموفق شد">
        <form className="space-y-3" onSubmit={async (e) => {
          e.preventDefault();
          const f = new FormData(e.currentTarget);
          if (await call("/lost", { version: it.version, reason_id: f.get("reason") || null, note: f.get("note") || null })) setLostOpen(false);
        }}>
          <Select name="reason" className="w-full" required aria-label="دلیل شکست" defaultValue="">
            <option value="" disabled>دلیل شکست را انتخاب کنید</option>
            {(reasons.data ?? []).filter((r) => !r.archived).map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
          </Select>
          <textarea name="note" className="w-full rounded-lg border p-2 text-sm" rows={3} placeholder="توضیح (اختیاری)" aria-label="توضیح" />
          <div className="flex justify-end gap-2"><Button type="button" variant="ghost" onClick={() => setLostOpen(false)}>انصراف</Button><Button variant="danger" type="submit">ثبت شکست</Button></div>
        </form>
      </Modal>
      <Modal open={!!planned} onClose={() => setPlanned(null)} title="فعالیت‌های برنامه‌ریزی‌شده">
        <p className="mb-2 text-sm">این معامله فعالیت‌های انجام‌نشده دارد. با آن‌ها چه کنیم؟</p>
        <ul className="mb-4 list-disc pr-5 text-sm">{(planned ?? []).map((p) => <li key={p.id}>{p.title} {p.due_at && `(${jDateTime(p.due_at)})`}</li>)}</ul>
        <div className="flex justify-end gap-2"><Button variant="outline" onClick={() => won("keep")}>بمانند</Button><Button variant="danger" onClick={() => won("cancel")}>لغو شوند</Button></div>
      </Modal>
      {linesOpen && <LinesEditor it={it} onClose={() => setLinesOpen(false)} onSaved={() => { setLinesOpen(false); refresh(); }} onError={fail} />}
      {moveOpen && <MovePipeline kind={moveOpen === "convert" ? "deal" : kind} convert={moveOpen === "convert"} current={it.pipeline_id} onClose={() => setMoveOpen("")}
        onPick={async (pid, sid) => {
          if (moveOpen === "convert") {
            try { const r = await api(`/items/${id}/convert`, { method: "POST", json: { pipeline_id: pid } }); router.push(`/deals/${r.deal_id}`); } catch (e) { fail(e); }
          } else if (await call("/move-pipeline", { pipeline_id: pid, stage_id: sid, version: it.version })) setMoveOpen("");
        }} />}
    </div>
  );
}
