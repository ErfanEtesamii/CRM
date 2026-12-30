"use client";
// Kanban (SPEC 4.2.2): arrow-shaped stage headers with count and sum, 20 cards per column with lazy load,
// drag and drop (dnd-kit: mouse, touch hold, keyboard) with optimistic move; on error the card snaps back and a toast explains why.
import { useEffect, useRef, useState, type ReactNode } from "react";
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

  const loading = useRef(new Set<string>());
  async function more(i: number) {
    const c = cols[i];
    if (c.items.length >= c.count || loading.current.has(c.stage.id)) return;
    loading.current.add(c.stage.id);
    try {
      const r = await api("/items/column", { method: "POST", json: { ...body, stage_id: c.stage.id, offset: c.items.length } });
      setCols((cs) => cs.map((x, j) => (j === i ? { ...x, items: [...x.items, ...r.items] } : x)));
    } catch (e) {
      onToast((e as ApiError).message);
    } finally {
      loading.current.delete(c.stage.id);
    }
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

  const hbar = useStickyScrollbar(cols);

  if (board.isLoading) return <div className="flex gap-3 overflow-hidden" role="status" aria-label="در حال بارگذاری">{Array.from({ length: 5 }, (_, i) => <div key={i} className="w-64 shrink-0 space-y-2 rounded-xl bg-card p-3"><div className="skeleton h-5 w-2/3" />{[0, 1, 2].map((k) => <div key={k} className="skeleton h-20" />)}</div>)}</div>;
  if (board.error) return <Empty title="خطا" hint={(board.error as Error).message} />;
  return (
    <DndContext sensors={sensors} onDragStart={onStart} onDragEnd={onEnd} onDragCancel={() => setActive(null)} accessibility={{ announcements: faAnnouncements, screenReaderInstructions: faInstructions }}>
    <div ref={hbar.ref} onScroll={hbar.onScroll} className="no-scrollbar flex min-h-[22rem] gap-3 overflow-x-auto" role="list" aria-label="کاریز">
      {cols.map((c, i) => (
        <DropZone key={c.stage.id} id={c.stage.id} label={c.stage.name} role="listitem" aria-label={c.stage.name} data-testid="stage-column" data-stage={c.stage.name}
          className="flex w-72 shrink-0 flex-col lg:w-auto lg:min-w-[16.5rem] lg:flex-1 overflow-hidden rounded-2xl border border-line bg-ov4 transition-colors duration-150"
          overClassName="!border-accent border-dashed !bg-brand-soft">
          <header className="relative z-10 px-4 pb-2.5 pt-3.5" title={c.stage.description || undefined}>
            <div className="flex items-center gap-2">
              <p className="min-w-0 flex-1 truncate text-sm font-extrabold">{c.stage.name}</p>
              <span className="rounded-full bg-ov8 px-2 py-0.5 text-xs font-bold text-hint"><Num>{c.count}</Num></span>
            </div>
            {c.sum !== null && kind === "deal" && <p className="mt-0.5 text-xs text-hint"><Num>{money(c.sum)}</Num></p>}
          </header>
          <div className="flex flex-1 flex-col gap-2 px-2 pb-2 pt-2">
            {i === 0 && <QuickAdd kind={kind} pipelineId={pipelineId} onDone={() => board.refetch()} />}
            {c.items.map((card) => (
              <DraggableCard key={card.id ?? card.title} id={String(card.id ?? card.title)} disabled={card.masked} data={{ card, from: c.stage.id, label: card.title }}>
                <ItemCard c={card} />
              </DraggableCard>
            ))}
            {c.items.length < c.count && <LoadMore key={c.items.length} onMore={() => more(i)}>نمایش بیشتر (<Num>{c.items.length}</Num> از <Num>{c.count}</Num>)</LoadMore>}
            {c.items.length === 0 && (
              <div className="flex flex-1 items-center justify-center rounded-lg border border-dashed border-line p-4 text-center text-xs text-hint">
                خالی
              </div>
            )}
          </div>
        </DropZone>
      ))}
    </div>
    {hbar.width > 0 && (
      <div ref={hbar.bar} onScroll={hbar.onBarScroll} aria-hidden tabIndex={-1} className="sticky bottom-14 z-10 overflow-x-auto bg-bg lg:bottom-0">
        <div className="h-px" style={{ width: hbar.width }} />
      </div>
    )}
    <DragOverlay dropAnimation={{ duration: 180, easing: "ease-out" }}>{active ? <div className="w-[17rem]"><ItemCard c={active} overlay /></div> : null}</DragOverlay>
    </DndContext>
  );
}

/** Loads the next page when it scrolls into view (the columns no longer scroll on their own); a click works too. */
function LoadMore({ onMore, children }: { onMore: () => void; children: ReactNode }) {
  const ref = useRef<HTMLButtonElement>(null);
  const cb = useRef(onMore);
  cb.current = onMore;
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const io = new IntersectionObserver(([e]) => { if (e.isIntersecting) { io.disconnect(); cb.current(); } }, { rootMargin: "200px 0px" });
    io.observe(el);
    return () => io.disconnect();
  }, []);
  return <button ref={ref} className="py-1 text-xs text-brand" onClick={onMore}>{children}</button>;
}

/** The page scrolls vertically, so the board's own horizontal scrollbar would sit far below the fold:
 *  a mirror scrollbar stuck to the bottom of the window stays in sync with it. */
function useStickyScrollbar(dep: unknown) {
  const [el, ref] = useState<HTMLDivElement | null>(null);
  const bar = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(0);
  useEffect(() => {
    if (!el) return;
    const measure = () => setWidth(el.scrollWidth > el.clientWidth + 1 ? el.scrollWidth : 0);
    measure();
    const ro = new ResizeObserver(measure);
    ro.observe(el);
    return () => ro.disconnect();
  }, [el, dep]);
  useEffect(() => { if (el && bar.current) bar.current.scrollLeft = el.scrollLeft; }, [el, width]);
  // Same direction (rtl) on both, so scrollLeft is copied as is. The scroll event caused by that copy must not be
  // copied back: it arrives a frame late, so it would pull the scrolled side backwards and cut its momentum.
  const echo = useRef<HTMLElement | null>(null);
  const copy = (from: HTMLElement | null, to: HTMLElement | null) => {
    if (!from || !to) return;
    if (echo.current === from) { echo.current = null; return; }
    if (Math.abs(from.scrollLeft - to.scrollLeft) < 1) return;
    echo.current = to;
    to.scrollLeft = from.scrollLeft;
  };
  return { ref, bar, width, onScroll: () => copy(el, bar.current), onBarScroll: () => copy(bar.current, el) };
}
