"use client";
// Pipeline editor (SPEC 4.2.6): name, «احتمال موفقیت معامله» and «شاخص فاسد کلی» toggles, one column per stage with
// probability, «شاخص راکد» / «شاخص فاسد» toggles + days; ⊕ between stages, drag to reorder, delete with a target stage.
import { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ChevronLeft, GripVertical, Plus, Trash2 } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import { faDigits, toAsciiDigits } from "@/lib/fa";
import { Button, Card, Info, Input, Modal, Select, Switch } from "@/components/ui";
import { KIND, usePipelines, type Kind } from "@/lib/pipelines";

type S = { id?: string; key: string; name: string; emoji: string; description: string; default_probability: number;
  stagnant_days: number | null; rotten_days: number | null; is_final: boolean; cadence_template_id?: string | null };
const blank = (): S => ({ key: Math.random().toString(36).slice(2), name: "", emoji: "", description: "", default_probability: 0, stagnant_days: null, rotten_days: null, is_final: false });
const STAGE_COLORS = ["var(--purple)", "var(--accent-2)", "var(--accent)", "var(--green-deco)", "var(--brand)", "var(--orange)"];
const num = (v: string) => { const n = parseInt(toAsciiDigits(v), 10); return Number.isFinite(n) ? n : 0; };

function Editor() {
  const sp = useSearchParams();
  const router = useRouter();
  const qc = useQueryClient();
  const kind = (sp.get("kind") as Kind) || "deal";
  const id = sp.get("id");
  const pipes = usePipelines(kind);
  const counts = useQuery<Record<string, number>>({ queryKey: ["stage-counts", id], queryFn: () => api(`/pipelines/${id}/stage-counts`), enabled: !!id });
  const cadences = useQuery<any[]>({ queryKey: ["cadences"], queryFn: () => api("/cadences") });
  async function setCadence(i: number, sid: string, tplId: string) {
    set(i, { cadence_template_id: tplId || null });
    try { await api(`/stages/${sid}/cadence`, { method: "PUT", json: { template_id: tplId || null } }); }
    catch (e) { setErr((e as ApiError).message); }
  }
  const [name, setName] = useState("");
  const [useProb, setUseProb] = useState(kind === "deal");
  const [rotten, setRotten] = useState<number | null>(null);
  const [stages, setStages] = useState<S[]>([blank()]);
  const [removed, setRemoved] = useState<Record<string, string | null>>({});
  const [ask, setAsk] = useState<{ stage: S; count: number } | null>(null);
  const [delOpen, setDelOpen] = useState(false);
  const [err, setErr] = useState("");
  const [drag, setDrag] = useState<number | null>(null);
  const [dirty, setDirty] = useState(false);
  const loaded = pipes.data?.items.find((p) => p.id === id);
  useEffect(() => {
    if (!loaded) return;
    setName(loaded.name); setUseProb(loaded.use_probability); setRotten(loaded.global_rotten_days);
    setStages(loaded.stages.map((s) => ({ ...s, key: s.id, emoji: s.emoji ?? "", description: s.description ?? "" })));
    setDirty(false);
  }, [loaded]);
  useEffect(() => {
    if (!dirty) return;
    const warn = (e: BeforeUnloadEvent) => { e.preventDefault(); e.returnValue = ""; };
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);
  const back = () => { if (dirty && !confirm("تغییرات ذخیره‌نشده از بین می‌روند. ادامه می‌دهید؟")) return; router.back(); };
  const set = (i: number, patch: Partial<S>) => { setDirty(true); setStages(stages.map((s, j) => (j === i ? { ...s, ...patch } : s))); };
  function removeStage(i: number) {
    const s = stages[i];
    const n = s.id ? counts.data?.[s.id] ?? 0 : 0;
    if (s.id && n > 0) return setAsk({ stage: s, count: n });
    setDirty(true);
    if (s.id) setRemoved({ ...removed, [s.id]: null });
    setStages(stages.filter((_, j) => j !== i));
  }
  function drop(to: number) {
    if (drag === null || drag === to) return;
    const a = [...stages];
    const [m] = a.splice(drag, 1);
    a.splice(to, 0, m);
    setDirty(true); setStages(a); setDrag(null);
  }
  async function save() {
    setErr("");
    const body = { kind, name, use_probability: useProb, global_rotten_days: rotten,
      stages: stages.map(({ key, ...s }) => ({ ...s, emoji: s.emoji || null, description: s.description || null })), removed };
    try {
      const r = await api(id ? `/pipelines/${id}` : "/pipelines", { method: id ? "PUT" : "POST", json: body });
      await api(`/pipelines/${r.id}/use`, { method: "POST" });
      await qc.invalidateQueries({ queryKey: ["pipelines", kind] });
      setDirty(false);
      router.push(`${KIND[kind].base}?pipeline=${r.id}`);
    } catch (e) { setErr((e as ApiError).message); }
  }
  async function deletePipeline(target: string, archive: boolean) {
    try {
      await api(`/pipelines/${id}/delete`, { method: "POST", json: { target_stage_id: target || null, archive_items: archive } });
      qc.invalidateQueries({ queryKey: ["pipelines", kind] });
      router.push(KIND[kind].base);
    } catch (e) { setErr((e as ApiError).message); }
  }
  const others = (pipes.data?.items ?? []).filter((p) => p.id !== id);
  return (
    <div className="space-y-4 pb-20">
      <div className="flex items-center gap-1 text-xs text-hint">
        <Link href="/settings" className="hover:text-brand">تنظیمات</Link><ChevronLeft size={12} aria-hidden />
        <Link href={KIND[kind].base} className="hover:text-brand">کاریزها</Link><ChevronLeft size={12} aria-hidden />
        <span>{id ? "ویرایش کاریز" : "کاریز جدید"}</span>
      </div>
      <h1 className="text-2xl font-black">{id ? `ویرایش کاریز «${name || "بدون نام"}»` : "کاریز جدید"}</h1>
      <div className="flex flex-wrap items-end gap-4 rounded-2xl border border-line bg-card p-4 shadow-sm">
        <div className="w-72"><label className="text-sm text-hint" htmlFor="pname">نام کاریز</label><Input id="pname" value={name} onChange={(e) => { setDirty(true); setName(e.target.value); }} /></div>
        {kind === "deal" && (
          <label className="flex items-center gap-2 text-sm"><Switch checked={useProb} onChange={(v) => { setDirty(true); setUseProb(v); }} label="احتمال موفقیت معامله" /> احتمال موفقیت معامله
            <Info text="هر مرحله یک احتمال پیش‌فرض دارد؛ با ورود معامله به مرحله، احتمال آن تنظیم می‌شود و در پیش‌بینی، جمع وزنی از آن ساخته می‌شود." /></label>
        )}
        <label className="flex items-center gap-2 text-sm"><Switch checked={rotten !== null} onChange={(v) => { setDirty(true); setRotten(v ? 30 : null); }} label="شاخص فاسد کلی" /> شاخص فاسد کلی
          {rotten !== null && <Input className="w-20" value={faDigits(rotten)} onChange={(e) => { setDirty(true); setRotten(Math.max(1, num(e.target.value))); }} aria-label="روزهای شاخص فاسد کلی" />}
          <Info text="اگر یک مورد این تعداد روز هیچ فعالیتی نداشته باشد «فاسد» حساب می‌شود؛ مرحله‌هایی که شاخص فاسد خودشان را دارند از عدد خودشان استفاده می‌کنند." /></label>
      </div>
      <div className="flex items-stretch gap-1 overflow-x-auto pb-4">
        {stages.map((s, i) => (
          <div key={s.key} className="flex items-stretch gap-1">
            <Card className="relative w-[272px] shrink-0 space-y-3 overflow-hidden pt-5 text-sm shadow-md" >
              <span className="absolute inset-x-0 top-0 h-1.5" style={{ background: STAGE_COLORS[i % STAGE_COLORS.length] }} aria-hidden />
              <div draggable onDragStart={() => setDrag(i)} onDragOver={(e) => e.preventDefault()} onDrop={() => drop(i)} className="flex cursor-grab items-center gap-2 font-extrabold text-hint" aria-label="جابه‌جایی"><GripVertical size={16} /> <span className="flex h-6 w-6 items-center justify-center rounded-full text-xs text-on-accent" style={{ background: STAGE_COLORS[i % STAGE_COLORS.length] }}>{faDigits(i + 1)}</span> مرحله {faDigits(i + 1)}</div>
              <div className="flex gap-1">
                <Input className="w-12 text-center" value={s.emoji} onChange={(e) => set(i, { emoji: e.target.value })} aria-label="ایموجی" placeholder="🙂" />
                <Input value={s.name} onChange={(e) => set(i, { name: e.target.value })} placeholder="عنوان مرحله" aria-label="عنوان مرحله" />
              </div>
              <textarea className="w-full rounded-xl border border-line bg-field p-2 text-xs" rows={2} value={s.description} placeholder="توضیح" aria-label="توضیح" onChange={(e) => set(i, { description: e.target.value })} />
              {kind === "deal" && useProb && (
                <label className="flex items-center justify-between">احتمال <Info text="احتمال پیش‌فرض موفقیت معاملاتی که وارد این مرحله می‌شوند." />
                  <Input className="w-20" value={faDigits(s.default_probability)} onChange={(e) => set(i, { default_probability: Math.min(100, num(e.target.value)) })} aria-label="احتمال" /></label>
              )}
              <label className="flex items-center gap-2"><Switch checked={s.stagnant_days !== null} onChange={(v) => set(i, { stagnant_days: v ? 7 : null })} label="شاخص راکد" /> شاخص راکد
                {s.stagnant_days !== null && <Input className="w-16" value={faDigits(s.stagnant_days)} onChange={(e) => set(i, { stagnant_days: Math.max(1, num(e.target.value)) })} aria-label="روزهای راکد" />}
                <Info text="اگر یک مورد بیش از این تعداد روز در این مرحله بماند، با نماد ساعت شنی «راکد» نشان داده می‌شود." /></label>
              <label className="flex items-center gap-2"><Switch checked={s.rotten_days !== null} onChange={(v) => set(i, { rotten_days: v ? 14 : null })} label="شاخص فاسد" /> شاخص فاسد
                {s.rotten_days !== null && <Input className="w-16" value={faDigits(s.rotten_days)} onChange={(e) => set(i, { rotten_days: Math.max(1, num(e.target.value)) })} aria-label="روزهای فاسد" />}
                <Info text="اگر یک مورد در این مرحله این تعداد روز هیچ فعالیتی نداشته باشد «فاسد» می‌شود." /></label>
              <label className="flex items-center gap-2"><Switch checked={s.is_final} onChange={(v) => set(i, { is_final: v })} label="مرحله پایانی" /> مرحله پایانی
                <Info text="با ورود معامله به این مرحله، «موفق شد» پیشنهاد می‌شود." /></label>
              {s.id ? (
                <label className="flex items-center justify-between gap-2 text-sm">برنامه پیگیری مرحله
                  <Select className="w-36" value={s.cadence_template_id ?? ""} onChange={(e) => setCadence(i, s.id!, e.target.value)} aria-label="برنامه پیگیری مرحله">
                    <option value="">بدون برنامه</option>
                    {(cadences.data ?? []).filter((c: any) => c.active).map((c: any) => <option key={c.id} value={c.id}>{c.name}</option>)}
                  </Select>
                </label>
              ) : <p className="text-xs text-hint">برنامه پیگیری پس از ذخیره این مرحله قابل انتخاب است.</p>}
              <a href="/settings/automation?tab=cadences" className="text-xs text-brand">ویرایش برنامه‌ها</a>
              {s.id && counts.data?.[s.id] ? <p className="text-xs text-hint">{faDigits(counts.data[s.id])} مورد در این مرحله</p> : null}
              <Button variant="ghost" className="w-full text-danger" disabled={stages.length === 1} onClick={() => removeStage(i)}><Trash2 size={14} /> حذف مرحله</Button>
            </Card>
            <button aria-label="افزودن مرحله" title="افزودن مرحله" className="self-center rounded-full border border-line bg-card p-1.5 text-brand shadow-sm transition hover:scale-110 hover:bg-brand-soft" onClick={() => { setDirty(true); const a = [...stages]; a.splice(i + 1, 0, blank()); setStages(a); }}><Plus size={14} /></button>
          </div>
        ))}
      </div>
      {err && <p className="text-sm text-danger" role="alert">{err}</p>}
      <div className="fixed inset-x-0 bottom-[calc(3.5rem+env(safe-area-inset-bottom))] z-20 lg:bottom-0 flex items-center gap-2 border-t bg-card p-3 shadow-pop lg:start-[var(--rail-w)]">
        <Button onClick={save}>ذخیره</Button>
        <Button variant="ghost" onClick={back}>انصراف</Button>
        {dirty && <span className="text-xs text-hint">تغییرات ذخیره‌نشده</span>}
        {id && <Button variant="danger" className="mr-auto" onClick={() => setDelOpen(true)}>حذف کاریز</Button>}
      </div>
      <Modal open={!!ask} onClose={() => setAsk(null)} title="حذف مرحله">
        {ask && <StageTarget ask={ask} stages={stages} onCancel={() => setAsk(null)} onPick={(target) => {
          setRemoved({ ...removed, [ask.stage.id!]: target });
          setStages(stages.filter((s) => s.key !== ask.stage.key));
          setAsk(null);
        }} />}
      </Modal>
      <Modal open={delOpen} onClose={() => setDelOpen(false)} title="حذف کاریز">
        <PipelineDelete others={others} onCancel={() => setDelOpen(false)} onDelete={deletePipeline} />
      </Modal>
    </div>
  );
}

function StageTarget({ ask, stages, onPick, onCancel }: { ask: { stage: S; count: number }; stages: S[]; onPick: (t: string) => void; onCancel: () => void }) {
  const [t, setT] = useState("");
  return (
    <div className="space-y-3 text-sm">
      <p>مرحله «{ask.stage.name}» {faDigits(ask.count)} مورد دارد. آن‌ها به کدام مرحله منتقل شوند؟</p>
      <Select className="w-full" value={t} onChange={(e) => setT(e.target.value)} aria-label="مرحله مقصد">
        <option value="">مرحله مقصد…</option>
        {stages.filter((s) => s.id && s.key !== ask.stage.key).map((s) => <option key={s.key} value={s.id}>{s.name}</option>)}
      </Select>
      <p className="text-xs text-hint">حذف پس از «ذخیره» انجام می‌شود و برای مالک سیستم اعلان امنیتی ارسال می‌شود.</p>
      <div className="flex justify-end gap-2"><Button variant="ghost" onClick={onCancel}>انصراف</Button><Button variant="danger" disabled={!t} onClick={() => onPick(t)}>حذف و انتقال</Button></div>
    </div>
  );
}

function PipelineDelete({ others, onDelete, onCancel }: { others: any[]; onDelete: (t: string, archive: boolean) => void; onCancel: () => void }) {
  const [t, setT] = useState("");
  return (
    <div className="space-y-3 text-sm">
      <p>موارد این کاریز را به کجا منتقل کنیم؟</p>
      <Select className="w-full" value={t} onChange={(e) => setT(e.target.value)} aria-label="مرحله مقصد">
        <option value="">انتقال به…</option>
        {others.map((p) => <optgroup key={p.id} label={p.name}>{p.stages.map((s: any) => <option key={s.id} value={s.id}>{s.name}</option>)}</optgroup>)}
      </Select>
      <p className="text-xs text-hint">اگر منتقل نکنید، موارد همراه کاریز بایگانی می‌شوند و فقط در لیست با فیلتر دیده می‌شوند. حذف کاریز یک رویداد امنیتی است.</p>
      <div className="flex flex-wrap justify-end gap-2">
        <Button variant="ghost" onClick={onCancel}>انصراف</Button>
        <Button variant="outline" onClick={() => onDelete("", true)}>حذف و بایگانی موارد</Button>
        <Button variant="danger" disabled={!t} onClick={() => onDelete(t, false)}>حذف و انتقال</Button>
      </div>
    </div>
  );
}

export default function Page() {
  return <Suspense><Editor /></Suspense>;
}
