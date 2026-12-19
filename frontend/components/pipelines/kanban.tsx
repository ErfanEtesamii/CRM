"use client";
// Kanban (SPEC 4.2.2): arrow-shaped stage headers with count and sum, 20 cards per column with lazy load,
// drag and drop (dnd-kit: mouse, touch hold, keyboard) with optimistic move; on error the card snaps back and a toast explains why.
import { useEffect, useState } from "react";
import { DndContext, DragOverlay, type DragEndEvent, type DragStartEvent } from "@dnd-kit/core";
import { useQuery } from "@tanstack/react-query";
import { api, ApiError } from "@/lib/api";
import { money } from "@/lib/fa";
import { Empty, ListSkeleton, Num } from "@/components/ui";
import ItemCard from "@/components/pipelines/item-card";
import QuickAdd from "@/components/pipelines/quick-add";
import { DraggableCard, DropZone, faAnnouncements, faInstructions, useBoardSensors } from "@/components/pipelines/dnd";
import { cleanQuick, type Card, type Kind, type Quick } from "@/lib/pipelines";

type Column = { stage: any; count: number; sum: number | null; items: Card[] };

// one colour per stage, cycling through the semantic palette (never raw colours)
const STAGE_COLORS = ["var(--purple)", "var(--accent-2)", "var(--accent)", "var(--green-deco)", "var(--brand)", "var(--orange)"];

export default function Kanban({ kind, pipelineId, quick, todayOnly, q, filter, refreshKey, onToast, onOfferWon, sort = "stage_entered" }: {
  kind: Kind; pipelineId: string; quick: Quick; todayOnly: boolean; q: string; filter: any; refreshKey: number; sort?: string;
  onToast: (m: string) => void; onOfferWon: (c: Card) => void;
}) {
  const body = { kind, pipeline_id: pipelineId, quick: cleanQuick(quick), today_and_past: todayOnly, q: q || null, filter, sort };
  const board = useQuery({ queryKey: ["board", body, refreshKey], queryFn: () => api("/items/board", { method: "POST", json: body }) });
  const [cols, setCols] = useState<Column[]>([]);
  const [active, setActive] = useState<Card | null>(null);
  const sensors = useBoardSensors();
  useEffect(() => { if (board.data) setCols(board.data.columns); }, [board.data]);

  async function more(i: number) {
    const c = cols[i];
    if (c.items.length >= c.count) return;
    const r = await api("/items/column", { method: "POST", json: { ...body, stage_id: c.stage.id, offset: c.items.length } });
    setCols((cs) => cs.map((x, j) => (j === i ? { ...x, items: [...x.items, ...r.items] } : x)));
  }

  function onStart(e: DragStartEvent) { setActive(e.active.data.current?.card ?? null); }
  function onEnd(e: DragEndEvent) {
    setActive(null);
    const card: Card | undefined = e.active.data.current?.card;
    if (card && e.over) drop({ card, from: e.active.data.current?.from }, String(e.over.id));
  }

  async function drop(d: { card: Card; from: string }, toStage: string) {
    if (d.from === toStage) return;
    const snapshot = cols;
    const amt = d.card.amount ?? 0;
    setCols((cs) => cs.map((c) => c.stage.id === d.from
      ? { ...c, count: c.count - 1, sum: c.sum === null ? null : c.sum - amt, items: c.items.filter((x) => x.id !== d.card.id) }
      : c.stage.id === toStage ? { ...c, count: c.count + 1, sum: c.sum === null ? null : c.sum + amt, items: [{ ...d.card, stage_id: toStage }, ...c.items] } : c));
    try {
      const r = await api(`/items/${d.card.id}/move`, { method: "POST", json: { stage_id: toStage, version: d.card.version } });
      setCols((cs) => cs.map((c) => (c.stage.id === toStage ? { ...c, items: c.items.map((x) => (x.id === r.id ? { ...x, ...r } : x)) } : c)));
      if (r.offer_won) onOfferWon(r);
    } catch (e) {
      setCols(snapshot);                      // snap back
      onToast((e as ApiError).message);
    }
  }

  if (board.isLoading) return <div className="flex gap-3 overflow-hidden" role="status" aria-label="در حال بارگذاری">{Array.from({ length: 5 }, (_, i) => <div key={i} className="w-64 shrink-0 space-y-2 rounded-xl bg-card p-3"><div className="skeleton h-5 w-2/3" />{[0, 1, 2].map((k) => <div key={k} className="skeleton h-20" />)}</div>)}</div>;
  if (board.error) return <Empty title="خطا" hint={(board.error as Error).message} />;
  return (
    <DndContext sensors={sensors} onDragStart={onStart} onDragEnd={onEnd} onDragCancel={() => setActive(null)} accessibility={{ announcements: faAnnouncements, screenReaderInstructions: faInstructions }}>
    <div className="flex h-[calc(100vh-13rem)] gap-3 overflow-x-auto pb-2" role="list" aria-label="کاریز">
      {cols.map((c, i) => (
        <DropZone key={c.stage.id} id={c.stage.id} label={c.stage.name} role="listitem" aria-label={c.stage.name} data-testid="stage-column" data-stage={c.stage.name}
          className="flex h-full w-72 shrink-0 flex-col overflow-hidden rounded-2xl border border-line bg-ov4 transition-colors duration-150"
          overClassName="!border-accent border-dashed !bg-brand-soft">
          <header className="relative z-10 px-4 pb-2.5 pt-3.5" title={c.stage.description || undefined}
            style={{ background: `color-mix(in srgb, ${STAGE_COLORS[i % STAGE_COLORS.length]} 13%, var(--card))` }}>
            <span className="absolute inset-x-0 top-0 h-1" style={{ background: STAGE_COLORS[i % STAGE_COLORS.length] }} aria-hidden />
            <div className="flex items-center gap-2">
              <p className="min-w-0 flex-1 truncate text-sm font-extrabold">{c.stage.emoji} {c.stage.name}</p>
              <span className="rounded-full px-2 py-0.5 text-xs font-bold" style={{ background: `color-mix(in srgb, ${STAGE_COLORS[i % STAGE_COLORS.length]} 22%, var(--card))` }}><Num>{c.count}</Num></span>
            </div>
            {c.sum !== null && kind === "deal" && <p className="mt-0.5 text-xs text-hint"><Num>{money(c.sum)}</Num></p>}
          </header>
          <div className="flex flex-1 flex-col gap-2 overflow-y-auto px-2 pb-2 pt-2"
            onScroll={(e) => { const t = e.currentTarget; if (t.scrollTop + t.clientHeight > t.scrollHeight - 40) more(i); }}>
            {i === 0 && <QuickAdd kind={kind} pipelineId={pipelineId} onDone={() => board.refetch()} />}
            {c.items.map((card) => (
              <DraggableCard key={card.id ?? card.title} id={String(card.id ?? card.title)} disabled={card.masked} data={{ card, from: c.stage.id, label: card.title }}>
                <ItemCard c={card} />
              </DraggableCard>
            ))}
            {c.items.length < c.count && <button className="text-xs text-brand" onClick={() => more(i)}>نمایش بیشتر (<Num>{c.items.length}</Num> از <Num>{c.count}</Num>)</button>}
            {c.items.length === 0 && (
              <div className="flex flex-1 items-center justify-center rounded-lg border border-dashed border-line p-4 text-center text-xs text-hint">
                موردی نیست — بکشید و رها کنید
              </div>
            )}
          </div>
        </DropZone>
      ))}
    </div>
    <DragOverlay dropAnimation={{ duration: 180, easing: "ease-out" }}>{active ? <div className="w-[17rem]"><ItemCard c={active} overlay /></div> : null}</DragOverlay>
    </DndContext>
  );
}
