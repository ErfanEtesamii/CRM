"use client";
// Deal / case detail page (SPEC 4.4): header with won / lost / close, clickable stage bar, info column on the
// right, composer + planned activities + timeline on the left.
import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Copy, Flag, Maximize2, MoreVertical, Pencil, Phone, Pin, Plus, Scale, X } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import { faDigits, money, toAsciiDigits } from "@/lib/fa";
import { jDate, jDateTime, jalaliToIso } from "@/lib/jalali";
import { AiPanel } from "@/components/ai/ai-panel";
import { Badge, Button, Card as Box, cn, Empty, Input, Modal, Num, Select, ListSkeleton, useFlash, useToast } from "@/components/ui";
import { HealthIcons } from "@/components/pipelines/item-card";
import PaymentsPanel from "@/components/billing/payments-panel";
import DealDocuments from "@/components/billing/deal-documents";
import LineItems, { toPayload } from "@/components/billing/line-items";
import WideModal from "@/components/billing/wide-modal";
import { KIND, useLookup, usePipelines, useUsers, type Kind } from "@/lib/pipelines";
import { ActivityLine, Reactions, useActivityUI, type ActivityUI } from "@/components/activities/activity-ui";
import ActivityForm from "@/components/activities/activity-form";
import TypeIcon from "@/components/activities/type-icon";

const TABS = [["all", "همه"], ["activities", "فعالیت‌ها"], ["notes", "یادداشت‌ها"], ["attachments", "پیوست‌ها"], ["changes", "سابقه"]];
const TONE: Record<string, "brand" | "green" | "red" | "stone"> = { open: "brand", won: "green", lost: "red", closed: "stone" };
const PAY_TONE: Record<string, "red" | "amber" | "green"> = { unpaid: "red", partial: "amber", paid: "green" };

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
  const [menu, setMenu] = useState(false);
  const [lostOpen, setLostOpen] = useState(false);
  const [planned, setPlanned] = useState<any[] | null>(null);
  const [linesOpen, setLinesOpen] = useState(false);
  const [moveOpen, setMoveOpen] = useState<"" | "move" | "convert">("");
  const [editTitle, setEditTitle] = useState(false);
  const [tab, setTab] = useState("all");
  const [big, setBig] = useState(false);
  const [asc, setAsc] = useState(false);
  const [moreTimes, setMoreTimes] = useState(false);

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
      {/* header */}
      <div className="flex flex-wrap items-start gap-3">
        <div className="min-w-0 flex-1">
          {editTitle ? (
            <form className="flex gap-2" onSubmit={async (e) => { e.preventDefault(); const t = new FormData(e.currentTarget).get("t"); if (await patch({ title: t })) setEditTitle(false); }}>
              <Input name="t" defaultValue={it.title} autoFocus aria-label="عنوان" />
              <Button type="submit">ذخیره</Button><Button type="button" variant="ghost" onClick={() => setEditTitle(false)}>انصراف</Button>
            </form>
          ) : (
            <h1 className="flex flex-wrap items-center gap-2 text-xl font-bold">
              {it.title} <span className="text-sm font-normal text-hint">#{faDigits(it.number)}</span>
              <Badge tone={TONE[it.status]}>{it.status_label}</Badge>
              {it.pinned && <Pin size={14} className="text-brand" aria-label="پین شده" />}
              {it.can.edit && <button aria-label="ویرایش عنوان" onClick={() => setEditTitle(true)}><Pencil size={14} className="text-hint" /></button>}
            </h1>
          )}
          <p className="text-sm text-hint">{KIND[kind].one} در کاریز «{it.pipeline.name}»{it.lost_reason ? ` · دلیل شکست: ${it.lost_reason}` : ""}</p>
        </div>
        <div className="flex items-center gap-2">
          {isOpen && kind === "deal" && <>
            <Button className="bg-success-solid hover:bg-success-solid" disabled={!it.can.won} onClick={() => won()}>موفق شد</Button>
            <Button variant="danger" disabled={!it.can.lost} onClick={() => setLostOpen(true)}>ناموفق شد</Button>
          </>}
          {isOpen && kind === "case" && <Button variant="outline" onClick={() => call("/close", { version: it.version })}>بستن کارت</Button>}
          {!isOpen && <Button variant="outline" onClick={() => call("/reopen", { version: it.version })}>بازگشایی</Button>}
          <AiPanel itemId={id} />
          <div className="relative">
            <Button variant="ghost" aria-label="منو" onClick={() => setMenu((m) => !m)}><MoreVertical size={18} /></Button>
            {menu && (
              <div className="absolute left-0 z-20 w-48 rounded-lg border bg-card p-1 text-sm shadow " onMouseLeave={() => setMenu(false)}>
                <MenuBtn onClick={() => { call("/pin"); setMenu(false); }}>{it.pinned ? "برداشتن پین" : "پین"}</MenuBtn>
                <MenuBtn onClick={() => { setEditTitle(true); setMenu(false); }}>ویرایش</MenuBtn>
                <MenuBtn onClick={async () => { setMenu(false); try { const r = await api(`/items/${id}/duplicate`, { method: "POST" }); router.push(`${KIND[kind].base}/${r.id}`); } catch (e) { fail(e); } }}>{kind === "deal" ? "کپی معامله" : "کپی کارت"}</MenuBtn>
                {isOpen && <MenuBtn onClick={() => { setMoveOpen("move"); setMenu(false); }}>انتقال به کاریز دیگر</MenuBtn>}
                {isOpen && kind === "case" && <MenuBtn onClick={() => { setMoveOpen("convert"); setMenu(false); }}>تبدیل به معامله</MenuBtn>}
                <MenuBtn danger onClick={remove}>حذف</MenuBtn>
              </div>
            )}
          </div>
        </div>
      </div>
      {/* stage bar */}
      <nav aria-label="مراحل" className="flex overflow-x-auto">
        {stages.map((s: any, i: number) => (
          <button key={s.id} disabled={!isOpen || !it.can.edit} title={s.description || s.name} aria-current={s.id === it.stage_id ? "step" : undefined}
            onClick={() => s.id !== it.stage_id && call("/move", { stage_id: s.id, version: it.version })}
            className={cn("min-w-28 flex-1 px-4 py-2 text-xs [clip-path:polygon(0_0,90%_0,100%_50%,90%_100%,0_100%,10%_50%)]",
              i < curIdx ? "bg-accent/70 text-on-accent" : i === curIdx ? "bg-accent font-bold text-on-accent" : "bg-card2 text-hint hover:bg-ov ")}>
            {s.emoji} {s.name}
          </button>
        ))}
      </nav>

      <div className="grid gap-4 lg:grid-cols-[22rem_1fr]">
        {/* right column */}
        <div className="space-y-4">
          <Box className="space-y-3 text-sm">
            <div>
              <p className="mb-1 text-hint">برچسب‌ها</p>
              <div className="flex flex-wrap items-center gap-1">
                {it.tags.map((t: any) => (
                  <span key={t.id} className="flex items-center gap-1 rounded-full px-2 py-0.5 text-xs text-on-solid" style={{ background: t.color }}>
                    {t.name}<button aria-label={`حذف ${t.name}`} onClick={() => patch({ tags: it.tags.filter((x: any) => x.id !== t.id).map((x: any) => x.id) })}><X size={10} /></button>
                  </span>
                ))}
                <Select className="py-0.5 text-xs" value="" aria-label="افزودن برچسب" onChange={(e) => e.target.value && patch({ tags: [...it.tags.map((x: any) => x.id), e.target.value] })}>
                  <option value="">+ برچسب</option>
                  {(tags.data ?? []).filter((t) => !it.tags.some((x: any) => x.id === t.id)).map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
                </Select>
              </div>
            </div>
            {kind === "deal" && <>
              {it.pipeline.use_probability && (
                <Field label={<><Scale size={14} aria-hidden /> احتمال موفقیت</>}>
                  <Inline value={it.probability === null ? "" : faDigits(it.probability) + "٪"} raw={it.probability ?? ""} onSave={(v) => patch({ probability: v === "" ? null : Number(toAsciiDigits(String(v))) })} />
                </Field>
              )}
              <Field label={<><Flag size={14} aria-hidden /> تاریخ احتمالی بستن</>}>
                <Inline value={jDate(it.expected_close_date)} raw={it.expected_close_date ? jDate(it.expected_close_date) : ""} placeholder="۱۴۰۵/۱۰/۳۰"
                  onSave={(v) => patch({ expected_close_date: v ? jalaliToIso(toAsciiDigits(String(v))) : null })} />
              </Field>
              <Field label="مبلغ">
                <div className="flex flex-wrap items-center gap-2">
                  <Inline value={it.amount === null ? "—" : money(it.amount)} raw={it.amount ?? ""} onSave={(v) => patch({ amount: Number(toAsciiDigits(String(v)).replace(/[^\d]/g, "")) })} />
                  {it.amount_differs && <span className="text-warning" title={`با جمع محصولات (${money(it.lines_total)}) فرق دارد`}>⚠</span>}
                  <Badge tone={PAY_TONE[it.payment_status]}>{it.payment_statuses[it.payment_status]}</Badge>
                </div>
                <button className="text-xs text-brand" onClick={() => setLinesOpen(true)}>{faDigits(it.lines_count)} محصول (ویرایش)</button>
              </Field>
            </>}
            <Field label="مسئول">
              <Select className="w-full" value={it.owner_id ?? ""} disabled={!it.can.edit} aria-label="مسئول" onChange={(e) => patch({ owner_id: e.target.value || null })}>
                {(users.data ?? []).filter((u) => u.is_active || u.id === it.owner_id).map((u) => <option key={u.id} value={u.id}>{u.full_name}</option>)}
              </Select>
            </Field>
            <Field label="توضیحات"><Description text={it.description} onSave={(v) => patch({ description: v })} /></Field>
            <div className="flex items-center gap-2 text-xs text-hint"><HealthIcons h={it.health} /> {it.health.no_next && "فعالیت بعدی ندارد"}</div>
            <Field label="شیوه آشنایی">
              <Select className="w-full" value={it.source_id ?? ""} aria-label="شیوه آشنایی" onChange={(e) => patch({ source_id: e.target.value || null })}>
                <option value="">—</option>
                {(sources.data ?? []).filter((s) => !s.archived || s.id === it.source_id).map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
              </Select>
            </Field>
            <Field label="معرف">{it.referrer ? <span className="flex items-center gap-2">{it.referrer}<button aria-label="حذف معرف" onClick={() => patch({ referrer_person_id: null })}><X size={12} /></button></span>
              : <PersonPicker onPick={(pid) => patch({ referrer_person_id: pid })} />}</Field>
          </Box>
          <Box className="space-y-2 text-sm">
            <p className="font-medium">شخص مرتبط</p>
            {it.person ? (
              <div>
                <Link href={`/people/${it.person.id}`} className="text-brand hover:underline">{it.person.name}</Link>
                {it.person.phones.map((p: any) => (
                  <div key={p.number} className="flex items-center gap-2 text-xs" dir="ltr">
                    <span>{faDigits(p.number)}</span>
                    <a href={`tel:${p.norm}`} aria-label="تماس"><Phone size={12} /></a>
                    <button aria-label="کپی" onClick={() => navigator.clipboard?.writeText(p.norm)}><Copy size={12} /></button>
                  </div>
                ))}
              </div>
            ) : <PersonPicker onPick={(pid) => patch({ person_id: pid })} />}
            <p className="font-medium">شرکت مرتبط</p>
            {it.company ? <Link href={`/companies/${it.company.id}`} className="text-brand hover:underline">{it.company.name}</Link>
              : <CompanyPicker onPick={(cid) => patch({ company_id: cid })} />}
          </Box>
          {kind === "deal" && <Box><PaymentsPanel it={it} onChanged={refresh} /></Box>}
          {kind === "deal" && it.person && <ClubBox itemId={id} personId={it.person.id} />}
          <Box className="space-y-1 text-sm">
            <p className="font-medium">نمایه فرصت</p>
            <p>تاریخ ایجاد: {jDate(it.profile.created_at)}</p>
            <p>عمر: {faDigits(it.profile.age_days)} روز</p>
            <p className={it.profile.inactive_alert ? "font-bold text-danger" : ""}>روزهای بدون فعالیت: {faDigits(it.profile.inactive_days)}{it.profile.rotten_days ? ` (شاخص فاسد: ${faDigits(it.profile.rotten_days)})` : ""}</p>
            <button className="text-xs text-brand" onClick={() => setMoreTimes((m) => !m)}>{moreTimes ? "بستن" : "مشاهده بیشتر"}</button>
            {moreTimes && <StageTimes id={id} />}
          </Box>
          <CustomFields kind={kind} values={it.custom} canCreate={it.can.create_field} onSave={(c) => patch({ custom: c })} />
          <Box className="space-y-2 text-sm">
            <p className="font-medium">افراد درگیر در {KIND[kind].one}</p>
            {it.people.map((p: any) => (
              <div key={p.person_id} className="flex items-center justify-between">
                <Link href={`/people/${p.person_id}`} className="text-brand">{p.name}</Link>
                <span className="flex items-center gap-2 text-xs text-hint">{p.role}<button aria-label="حذف" onClick={() => call(`/people/${p.person_id}`, undefined, "DELETE")}><X size={12} /></button></span>
              </div>
            ))}
            <InvolvedAdd onAdd={(pid, role) => call("/people", { person_id: pid, role })} />
          </Box>
          <Box className="space-y-2 text-sm">
            <p className="font-medium">{kind === "deal" ? "کارت‌های مرتبط" : "موارد مرتبط"}</p>
            {it.links.map((l: any) => (
              <div key={l.id} className="flex items-center justify-between">
                <Link href={`${KIND[l.kind as Kind].base}/${l.id}`} className="text-brand">{l.title}</Link>
                <span className="flex items-center gap-2"><Badge tone={TONE[l.status]}>{l.status_label}</Badge>
                  <button aria-label="حذف ارتباط" onClick={() => call(`/links/${l.id}`, undefined, "DELETE")}><X size={12} /></button></span>
              </div>
            ))}
            <LinkAdd onAdd={(oid) => call("/links", { linked_item_id: oid })} />
          </Box>
        </div>
        {/* left column */}
        <div className="space-y-4">
          <Composer it={it} ui={ui} onNote={() => qc.invalidateQueries({ queryKey: ["timeline", id] })} />
          <Box>
            <p className="mb-2 font-medium" data-testid="planned-title">فعالیت‌های برنامه‌ریزی شده {tl.data ? `(${faDigits(tl.data.planned.length)})` : ""}</p>
            {(tl.data?.planned ?? []).length === 0
              ? <Empty title="فعالیت برنامه‌ریزی‌شده‌ای نیست" hint={isOpen ? "هر مورد باز باید یک قدم بعدی داشته باشد." : undefined} />
              : <div className="space-y-2">{tl.data.planned.map((a: any) => <ActivityLine key={a.id} a={a} ui={ui} />)}</div>}
          </Box>
          <Box>
            <div className="mb-3 flex flex-wrap items-center gap-2">
              <p className="font-medium">تاریخچه</p>
              <div role="tablist" className="flex gap-1 text-sm">
                {TABS.map(([k, l]) => <button key={k} role="tab" aria-selected={tab === k} onClick={() => setTab(k)} className={cn("rounded-lg px-2 py-1", tab === k ? "bg-brand-soft text-brand" : "text-hint")}>{l}</button>)}
              </div>
              <Button variant="ghost" className="mr-auto" onClick={() => setAsc((a) => !a)}>{asc ? "قدیمی‌ترین اول" : "جدیدترین اول"}</Button>
              <Button variant="ghost" onClick={() => setBig(true)}><Maximize2 size={14} /> بزرگ‌تر ببین و فیلتر کن</Button>
            </div>
            <Timeline items={timeline} ui={ui} onChange={() => qc.invalidateQueries({ queryKey: ["timeline", id] })} />
          </Box>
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
      <Modal open={big} onClose={() => setBig(false)} title="تاریخچه">
        <BigTimeline items={hist.data ?? []} />
      </Modal>
    </div>
  );
}

function MenuBtn({ children, onClick, danger }: { children: React.ReactNode; onClick: () => void; danger?: boolean }) {
  return <button className={cn("w-full rounded p-2 text-right", danger ? "text-danger hover:bg-danger-soft" : "hover:bg-ov")} onClick={onClick}>{children}</button>;
}

function Field({ label, children }: { label: React.ReactNode; children: React.ReactNode }) {
  return <div><p className="mb-1 flex items-center gap-1 text-hint">{label}</p>{children}</div>;
}

function Inline({ value, raw, onSave, placeholder }: { value: string; raw: any; onSave: (v: string) => Promise<boolean> | void; placeholder?: string }) {
  const [edit, setEdit] = useState(false);
  const [v, setV] = useState(String(raw ?? ""));
  useEffect(() => setV(String(raw ?? "")), [raw]);
  if (!edit) return <button className="text-right hover:text-brand" onClick={() => setEdit(true)}>{value || "—"} <Pencil size={11} className="inline text-hint" aria-hidden /></button>;
  return (
    <form className="flex gap-1" onSubmit={async (e) => { e.preventDefault(); await onSave(v); setEdit(false); }}>
      <Input value={v} onChange={(e) => setV(e.target.value)} autoFocus placeholder={placeholder} className="py-1" />
      <Button type="submit" className="py-1">✓</Button>
    </form>
  );
}

function Description({ text, onSave }: { text: string | null; onSave: (v: string) => void }) {
  const [more, setMore] = useState(false);
  const [edit, setEdit] = useState(false);
  if (edit) return (
    <form onSubmit={(e) => { e.preventDefault(); onSave(String(new FormData(e.currentTarget).get("d") ?? "")); setEdit(false); }}>
      <textarea name="d" defaultValue={text ?? ""} rows={4} className="w-full rounded-lg border p-2" aria-label="توضیحات" />
      <Button type="submit">ذخیره</Button>
    </form>
  );
  const long = (text ?? "").length > 140;
  return (
    <div>
      <p className="whitespace-pre-line">{text ? (more || !long ? text : text.slice(0, 140) + "…") : "—"}</p>
      <div className="flex gap-3 text-xs">
        {long && <button className="text-brand" onClick={() => setMore((m) => !m)}>{more ? "کمتر" : "بیشتر"}</button>}
        <button className="text-brand" onClick={() => setEdit(true)}>ویرایش</button>
      </div>
    </div>
  );
}

function usePeopleSearch(q: string, path = "/people/query") {
  const [hits, setHits] = useState<any[]>([]);
  useEffect(() => {
    if (q.trim().length < 2) return setHits([]);
    const t = setTimeout(() => api(path, { method: "POST", json: { q, size: 6 } }).then((r) => setHits(r.items.filter((x: any) => x.id))).catch(() => {}), 250);
    return () => clearTimeout(t);
  }, [q, path]);
  return hits;
}

function PersonPicker({ onPick, path = "/people/query", placeholder = "+ وصل کردن یک شخص" }: { onPick: (id: string) => void; path?: string; placeholder?: string }) {
  const [q, setQ] = useState("");
  const hits = usePeopleSearch(q, path);
  return (
    <div className="relative">
      <Input placeholder={placeholder} value={q} onChange={(e) => setQ(e.target.value)} className="py-1" aria-label={placeholder} />
      {hits.length > 0 && (
        <ul className="absolute z-10 mt-1 w-full rounded-lg border bg-card shadow ">
          {hits.map((h) => <li key={h.id}><button className="w-full p-2 text-right hover:bg-ov" onClick={() => { onPick(h.id); setQ(""); }}>{h.title}</button></li>)}
        </ul>
      )}
    </div>
  );
}

function CompanyPicker({ onPick }: { onPick: (id: string) => void }) {
  return <PersonPicker onPick={onPick} path="/companies/query" placeholder="+ وصل کردن یک شرکت" />;
}

function InvolvedAdd({ onAdd }: { onAdd: (pid: string, role: string | null) => void }) {
  const [role, setRole] = useState("");
  return (
    <div className="flex gap-1">
      <Select className="py-1 text-xs" value={role} onChange={(e) => setRole(e.target.value)} aria-label="نقش">
        <option value="">نقش…</option><option>تصمیم‌گیرنده</option><option>تحویل‌گیرنده</option><option>کارشناس خرید</option><option>پرداخت‌کننده</option>
      </Select>
      <div className="flex-1"><PersonPicker onPick={(pid) => onAdd(pid, role || null)} placeholder="+ افزودن شخص" /></div>
    </div>
  );
}

function LinkAdd({ onAdd }: { onAdd: (id: string) => void }) {
  const [q, setQ] = useState("");
  const [hits, setHits] = useState<any[]>([]);
  useEffect(() => {
    if (q.trim().length < 2) return setHits([]);
    const t = setTimeout(async () => {
      const [a, b] = await Promise.all(["deal", "case"].map((k) => api("/items/query", { method: "POST", json: { kind: k, q, size: 4 } }).catch(() => ({ items: [] }))));
      setHits([...a.items, ...b.items].filter((x: any) => x.id));
    }, 250);
    return () => clearTimeout(t);
  }, [q]);
  return (
    <div className="relative">
      <Input placeholder="+ وصل کردن معامله یا کارت (عنوان یا شماره)" value={q} onChange={(e) => setQ(e.target.value)} className="py-1" aria-label="وصل کردن مورد" />
      {hits.length > 0 && (
        <ul className="absolute z-10 mt-1 w-full rounded-lg border bg-card shadow ">
          {hits.map((h) => <li key={h.id}><button className="w-full p-2 text-right hover:bg-ov" onClick={() => { onAdd(h.id); setQ(""); }}>{KIND[h.kind as Kind].one}: {h.title} #{faDigits(h.number)}</button></li>)}
        </ul>
      )}
    </div>
  );
}

function CustomFields({ kind, values, canCreate, onSave }: { kind: Kind; values: Record<string, any>; canCreate: boolean; onSave: (v: any) => void }) {
  const qc = useQueryClient();
  const defs = useQuery<any[]>({ queryKey: ["custom-fields", kind], queryFn: () => api(`/custom-fields/${kind}`) });
  const [create, setCreate] = useState(false);
  if (!defs.data?.length && !canCreate) return null;
  return (
    <Box className="space-y-2 text-sm">
      <p className="font-medium">فیلدهای اضافه</p>
      {(defs.data ?? []).map((d) => (
        <Field key={d.id} label={d.label}>
          {d.type === "bool" ? <input type="checkbox" checked={!!values[d.id]} onChange={(e) => onSave({ ...values, [d.id]: e.target.checked })} aria-label={d.label} />
            : d.type === "select" ? (
              <Select className="w-full" value={values[d.id] ?? ""} aria-label={d.label} onChange={(e) => onSave({ ...values, [d.id]: e.target.value || null })}>
                <option value="">—</option>{(d.options ?? []).map((o: any) => <option key={o.value ?? o} value={o.value ?? o}>{o.label ?? o}</option>)}
              </Select>
            ) : <Inline value={values[d.id] === undefined ? "—" : String(values[d.id])} raw={values[d.id] ?? ""} onSave={(v) => onSave({ ...values, [d.id]: v === "" ? null : d.type === "number" ? Number(toAsciiDigits(v)) : v })} />}
        </Field>
      ))}
      {canCreate && <button className="text-xs text-brand" onClick={() => setCreate(true)}>+ ایجاد فیلد جدید</button>}
      <Modal open={create} onClose={() => setCreate(false)} title="فیلد جدید">
        <form className="space-y-3" onSubmit={async (e) => {
          e.preventDefault();
          const f = new FormData(e.currentTarget);
          await api(`/custom-fields/${kind}`, { method: "POST", json: { label: f.get("label"), type: f.get("type") } });
          qc.invalidateQueries({ queryKey: ["custom-fields", kind] });
          setCreate(false);
        }}>
          <Input name="label" required placeholder="عنوان فیلد" aria-label="عنوان فیلد" />
          <Select name="type" className="w-full" aria-label="نوع">
            <option value="text">متن</option><option value="number">عدد</option><option value="bool">بله/خیر</option>
          </Select>
          <div className="flex justify-end"><Button type="submit">ایجاد</Button></div>
        </form>
      </Modal>
    </Box>
  );
}

function StageTimes({ id }: { id: string }) {
  const t = useQuery<any[]>({ queryKey: ["item", id, "stage-times"], queryFn: () => api(`/items/${id}/stage-times`) });
  return (
    <ul className="space-y-1 text-xs">
      {(t.data ?? []).map((s) => <li key={s.stage_id} className="flex justify-between"><span>{s.stage}</span><span>{faDigits(s.days)} روز</span></li>)}
    </ul>
  );
}

function Timeline({ items, ui, onChange }: { items: any[]; ui?: ActivityUI; onChange?: () => void }) {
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
                <p className="text-xs text-hint">{jDateTime(a.done_at)} · {a.owner.name} · {a.type?.name}{a.comments ? ` · ${faDigits(a.comments)} نظر` : ""}</p>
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
              <p className="text-xs text-hint">{jDateTime(e.at)} · {e.type === "stage" ? "جابه‌جایی مرحله" : "تغییر"}</p>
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

/** Composer: starts collapsed (one row of tabs + a single input); a tab or the input expands the full form in place. */
function Composer({ it, ui, onNote }: { it: any; ui: ActivityUI; onNote: () => void }) {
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
          <textarea value={body} onChange={(e) => setBody(e.target.value)} rows={3} autoFocus aria-label="متن یادداشت" placeholder="یادداشت بنویسید… (#برچسب و @همکار)" className="w-full rounded-lg border p-2 text-sm" />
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

function LinesEditor({ it, onClose, onSaved, onError }: { it: any; onClose: () => void; onSaved: () => void; onError: (e: unknown) => void }) {
  const [rows, setRows] = useState<any[]>(it.lines.length ? it.lines : [{ title: "", qty: 1, unit_price: 0, discount_type: "amount", discount_value: 0, tax_percent: 0 }]);
  async function save(keep: boolean) {
    try {
      await api(`/items/${it.id}/lines?keep_manual_amount=${keep}`, { method: "PUT", json: toPayload(rows) });
      onSaved();
    } catch (e) { onError(e); }
  }
  return (
    <WideModal title="محصولات معامله" size="lg" onClose={onClose}>
      <LineItems rows={rows} onChange={setRows} itemId={it.id} />
      <div className="mt-4 flex flex-wrap justify-end gap-2">
        <Button variant="ghost" onClick={onClose}>انصراف</Button>
        {it.amount_manual && <Button variant="outline" onClick={() => save(true)}>ذخیره و نگه‌داشتن مبلغ دستی</Button>}
        <Button onClick={() => save(false)}>ذخیره (مبلغ = جمع محصولات)</Button>
      </div>
    </WideModal>
  );
}

function MovePipeline({ kind, convert, current, onClose, onPick }: { kind: Kind; convert: boolean; current: string; onClose: () => void; onPick: (pid: string, sid?: string) => void }) {
  const pipes = usePipelines(kind);
  const [pid, setPid] = useState("");
  const [sid, setSid] = useState("");
  const p = pipes.data?.items.find((x) => x.id === pid);
  return (
    <Modal open onClose={onClose} title={convert ? "تبدیل به معامله" : "انتقال به کاریز دیگر"}>
      <div className="space-y-3 text-sm">
        <Select className="w-full" value={pid} onChange={(e) => { setPid(e.target.value); setSid(""); }} aria-label="کاریز">
          <option value="">کاریز را انتخاب کنید</option>
          {(pipes.data?.items ?? []).filter((x) => convert || x.id !== current).map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}
        </Select>
        {!convert && p && (
          <Select className="w-full" value={sid} onChange={(e) => setSid(e.target.value)} aria-label="مرحله">
            <option value="">مرحله اول</option>{p.stages.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
          </Select>
        )}
        {convert && <p className="text-hint">معامله در مرحله اول این کاریز با همان شخص، شرکت، مسئول و برچسب‌ها ساخته می‌شود و این کارت بسته می‌شود.</p>}
        <div className="flex justify-end gap-2"><Button variant="ghost" onClick={onClose}>انصراف</Button><Button disabled={!pid} onClick={() => onPick(pid, sid || undefined)}>{convert ? "تبدیل" : "انتقال"}</Button></div>
      </div>
    </Modal>
  );
}

function ClubBox({ itemId, personId }: { itemId: string; personId: string }) {
  const card = useQuery<any>({ queryKey: ["club", "person", personId], queryFn: () => api(`/club/person/${personId}`) });
  const preview = useQuery<any>({ queryKey: ["club", "preview-earn", itemId], queryFn: () => api(`/club/preview-earn?item_id=${itemId}`) });
  const [enrolling, setEnrolling] = useState(false);
  const qc = useQueryClient();
  const toast = useToast();
  if (card.isLoading || preview.isLoading) return null;
  const member = card.data;
  const pv = preview.data;
  if (!pv?.channel_eligible) return null;
  return (
    <Box className="space-y-2 text-sm">
      <p className="font-medium">باشگاه مشتریان</p>
      {member ? (
        <div className="flex items-center justify-between">
          <Badge tone="brand">{member.tier.name}</Badge>
          <span className="text-xs text-hint">امتیاز موجود: <Num>{member.points_available}</Num></span>
        </div>
      ) : (
        <p className="text-xs text-hint">این شخص هنوز عضو باشگاه نیست.</p>
      )}
      {pv.points > 0 && (
        <p className="text-xs text-hint">
          این معامله <Num>{pv.points}</Num> امتیاز به {pv.tier_name} اضافه می‌کند{pv.first_purchase_bonus ? " (شامل جایزه اولین خرید)" : ""}.
        </p>
      )}
      {!member && (
        <Button
          variant="outline"
          disabled={enrolling}
          onClick={async () => {
            setEnrolling(true);
            try {
              await api(`/club/person/${personId}/enroll`, { method: "POST" });
              qc.invalidateQueries({ queryKey: ["club", "person", personId] });
              toast.success("به باشگاه مشتریان اضافه شد");
            } catch (e) {
              toast.error(e instanceof ApiError ? e.message : "خطا در عضویت");
            } finally {
              setEnrolling(false);
            }
          }}
        >
          عضویت در باشگاه
        </Button>
      )}
      {member && <Link href={`/club-admin/members/${member.id}`} className="text-xs text-brand">مشاهده در باشگاه</Link>}
    </Box>
  );
}
