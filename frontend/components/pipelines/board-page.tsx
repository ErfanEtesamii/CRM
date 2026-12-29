"use client";
// Deals / cases home (SPEC 4.2.1-4): pipeline switcher (remembered per user), view switch کاریز / لیست / پیش‌بینی,
// «همه» vs «امروز و تاریخ گذشته», refresh, add, quick filter and the advanced query builder.
import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useQueryClient } from "@tanstack/react-query";
import { ChevronDown, Filter, Pencil, Plus, RefreshCw } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import { Button, cn, Empty, Input, Modal, ListSkeleton, Select, useFlash } from "@/components/ui";
import FilterBuilder from "@/components/filter-builder";
import Kanban from "@/components/pipelines/kanban";
import ListView from "@/components/pipelines/list-view";
import ForecastView from "@/components/pipelines/forecast-view";
import QuickFilter from "@/components/pipelines/quick-filter";
import QuickAdd from "@/components/pipelines/quick-add";
import BoardGlance from "@/components/pipelines/board-glance";
import { KIND, usePipelines, type Card, type Kind, type Quick } from "@/lib/pipelines";

const emptyFilter = { op: "and" as const, items: [] as any[] };
type View = "kanban" | "list" | "forecast";

export default function BoardPage({ kind }: { kind: Kind }) {
  const sp = useSearchParams();
  const router = useRouter();
  const qc = useQueryClient();
  const pipes = usePipelines(kind);
  const [pid, setPid] = useState<string | null>(null);
  const [switcher, setSwitcher] = useState(false);
  const view = (sp.get("view") as View) || "kanban";
  const [today, setToday] = useState(false);
  const [quick, setQuick] = useState<Quick>({});
  const [showQuick, setShowQuick] = useState(false);
  const [adv, setAdv] = useState<any>(emptyFilter);
  const [advOpen, setAdvOpen] = useState(false);
  const [q, setQ] = useState("");
  const [sort, setSort] = useState<string>(() => { try { return localStorage.getItem(`faraz-board-sort-${kind}`) || "stage_entered"; } catch { return "stage_entered"; } });
  const changeSort = (v: string) => { setSort(v); try { localStorage.setItem(`faraz-board-sort-${kind}`, v); } catch { /* ignore */ } };
  const [rk, setRk] = useState(0);
  const setToast = useFlash();
  const [won, setWon] = useState<Card | null>(null);
  const [add, setAdd] = useState(false);
  useEffect(() => {
    if (!pipes.data || pid) return;
    setPid(sp.get("pipeline") || pipes.data.last_used || pipes.data.items[0]?.id || null);
  }, [pipes.data, pid, sp]);

  const pipe = pipes.data?.items.find((p) => p.id === pid);
  function choose(id: string) {
    setPid(id);
    setSwitcher(false);
    api(`/pipelines/${id}/use`, { method: "POST" }).catch(() => {});
  }
  const setView = (v: View) => router.replace(`${KIND[kind].base}?view=${v}`);
  const advFilter = adv.items.length ? adv : null;

  async function markWon(c: Card) {
    try { await api(`/items/${c.id}/won`, { method: "POST", json: {} }); setRk((k) => k + 1); setToast("معامله موفق شد 🎉"); }
    catch (e) { setToast((e as ApiError).message); }
    setWon(null);
  }

  if (pipes.isLoading) return <ListSkeleton rows={6} />;
  if (!pipes.data?.items.length) return (
    <Empty title={`هنوز کاریز ${KIND[kind].one} ندارید`} hint={pipes.data?.can_edit ? "از «ایجاد کاریز» شروع کنید" : "از مدیر سیستم بخواهید کاریز بسازد"} />
  );
  const views: [View, string][] = kind === "deal" ? [["kanban", "کاریز"], ["list", "لیست"], ["forecast", "پیش‌بینی"]] : [["kanban", "کاریز"], ["list", "لیست"]];
  return (
    <div className="space-y-3">
      <div className="flex min-h-12 flex-wrap items-center gap-2">
        <h1 className="ms-1">{KIND[kind].many}</h1>
        <div className="relative">
          <button onClick={() => setSwitcher((s) => !s)} className="flex items-center gap-1 rounded-lg border bg-card px-3 py-2 text-sm font-bold " aria-haspopup="listbox" aria-expanded={switcher}>
            {view === "list" && !pid ? `همه ${KIND[kind].many}` : pipe?.name} <ChevronDown size={14} />
          </button>
          {switcher && (
            <div className="absolute z-30 mt-1 w-64 rounded-lg border bg-card p-1 text-sm shadow-lg " role="listbox" onMouseLeave={() => setSwitcher(false)}>
              {pipes.data.items.map((p) => (
                <div key={p.id} className={cn("flex items-center justify-between rounded px-2 py-1.5 hover:bg-ov", p.id === pid && "bg-brand-soft")}>
                  <button role="option" aria-selected={p.id === pid} className="flex-1 text-right" onClick={() => choose(p.id)}>{p.name}</button>
                  {pipes.data!.can_edit && <Link href={`/pipelines/edit?kind=${kind}&id=${p.id}`} aria-label={`ویرایش ${p.name}`}><Pencil size={14} /></Link>}
                </div>
              ))}
              {pipes.data.can_edit && <Link href={`/pipelines/edit?kind=${kind}`} className="mt-1 block border-t px-2 pt-2 text-brand">+ ایجاد کاریز</Link>}
            </div>
          )}
        </div>
        <div role="tablist" className="flex rounded-lg border border-[var(--border-strong)] bg-card p-0.5">
          {views.map(([v, l]) => <button key={v} role="tab" aria-selected={view === v} onClick={() => setView(v)} className={cn("rounded-md px-3 py-1.5 text-sm", view === v ? "bg-brand-soft font-bold text-brand" : "text-hint")}>{l}</button>)}
        </div>
        {view === "kanban" && (
          <div role="tablist" className="flex rounded-lg border border-[var(--border-strong)] bg-card p-0.5">
            <button role="tab" aria-selected={!today} onClick={() => setToday(false)} className={cn("rounded-md px-3 py-1.5 text-sm", !today ? "bg-brand-soft font-bold text-brand" : "text-hint")}>همه</button>
            <button role="tab" aria-selected={today} onClick={() => setToday(true)} className={cn("rounded-md px-3 py-1.5 text-sm", today ? "bg-brand-soft font-bold text-brand" : "text-hint")}>امروز و تاریخ گذشته</button>
          </div>
        )}
        <Input className="w-40" placeholder="جستجو" title="عنوان، شماره یا شخص" value={q} onChange={(e) => setQ(e.target.value)} aria-label="جستجو" />
        {view === "kanban" && <Select aria-label="ترتیب نمایش" title="ترتیب نمایش کارت‌ها" value={sort} onChange={(e) => changeSort(e.target.value)}>
          {[["stage_entered", "ورود به مرحله"], ["created", "تاریخ ثبت"], ["next_activity", "فعالیت بعدی"], ["last_activity", "آخرین فعالیت"], ...(kind === "deal" ? [["amount", "مبلغ"], ["close_date", "تاریخ احتمالی بستن"]] : []), ["title", "عنوان"]].map(([k, l]) => <option key={k} value={k}>{l}</option>)}
        </Select>}
        <Button variant={showQuick ? "primary" : "outline"} onClick={() => setShowQuick((s) => !s)}><Filter size={16} /> فیلتر سریع</Button>
        {advFilter && <Button variant="ghost" onClick={() => setAdv(emptyFilter)}>حذف فیلتر پیشرفته</Button>}
        <Button variant="ghost" aria-label="بازخوانی" onClick={() => { setRk((k) => k + 1); qc.invalidateQueries({ queryKey: ["board"] }); }}><RefreshCw size={16} /></Button>
        <Button className="mr-auto" onClick={() => setAdd(true)}><Plus size={16} /> {KIND[kind].add}</Button>
      </div>
      {pid && <BoardGlance kind={kind} pipelineId={pid} quick={quick} setQuick={setQuick} refreshKey={rk} />}
      <div className="flex gap-3">
        {showQuick && <QuickFilter kind={kind} value={quick} onChange={setQuick} onClose={() => setShowQuick(false)} onAdvanced={() => { setAdvOpen(true); setView("list"); }} />}
        <div className="min-w-0 flex-1">
          {view === "kanban" && pid && <Kanban kind={kind} pipelineId={pid} sort={sort} quick={quick} todayOnly={today} q={q} filter={advFilter} refreshKey={rk} onToast={setToast} onOfferWon={setWon} />}
          {view === "list" && <ListView kind={kind} pipelineId={pid} quick={quick} q={q} filter={advFilter} refreshKey={rk} onToast={setToast} />}
          {view === "forecast" && pid && <ForecastView pipelineId={pid} quick={quick} filter={advFilter} refreshKey={rk} onToast={setToast} />}
        </div>
      </div>
      <Modal open={advOpen} onClose={() => setAdvOpen(false)} title="فیلتر پیشرفته">
        <FilterBuilder entity={kind} value={adv} onChange={setAdv} />
        <div className="mt-4 flex justify-end"><Button onClick={() => setAdvOpen(false)}>اعمال</Button></div>
      </Modal>
      <Modal open={!!won} onClose={() => setWon(null)} title="مرحله پایانی">
        <p className="text-sm">«{won?.title}» به مرحله پایانی رسید. معامله موفق شد؟</p>
        <div className="mt-4 flex justify-end gap-2">
          <Button variant="ghost" onClick={() => setWon(null)}>فعلاً نه</Button>
          <Button className="bg-success-solid hover:bg-success-solid" onClick={() => won && markWon(won)}>موفق شد</Button>
        </div>
      </Modal>
      <Modal open={add} onClose={() => setAdd(false)} title={KIND[kind].add}>
        {pid && <AddForm kind={kind} pipelineId={pid} onDone={() => { setAdd(false); setRk((k) => k + 1); }} />}
      </Modal>
    </div>
  );
}

function AddForm({ kind, pipelineId, onDone }: { kind: Kind; pipelineId: string; onDone: () => void }) {
  // the same form as the column quick-add, opened from the toolbar
  return <QuickAdd kind={kind} pipelineId={pipelineId} onDone={onDone} startOpen />;
}
