"use client";
// Kanban (SPEC 4.2.2): arrow-shaped stage headers with count and sum, 20 cards per column with lazy load,
// HTML5 drag and drop with optimistic move; on error the card snaps back and a toast explains why.
import { useEffect, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api, ApiError } from "@/lib/api";
import { money } from "@/lib/fa";
import { Empty, ListSkeleton, Num } from "@/components/ui";
import ItemCard from "@/components/pipelines/item-card";
import QuickAdd from "@/components/pipelines/quick-add";
import { cleanQuick, type Card, type Kind, type Quick } from "@/lib/pipelines";

type Column = { stage: any; count: number; sum: number | null; items: Card[] };

// one colour per stage, cycling through the semantic palette (never raw colours)
const STAGE_COLORS = ["var(--purple)", "var(--accent-2)", "var(--accent)", "var(--green-deco)", "var(--brand)", "var(--orange)"];

export default function Kanban({ kind, pipelineId, quick, todayOnly, q, filter, refreshKey, onToast, onOfferWon }: {
  kind: Kind; pipelineId: string; quick: Quick; todayOnly: boolean; q: string; filter: any; refreshKey: number;
  onToast: (m: string) => void; onOfferWon: (c: Card) => void;
}) {
  const body = { kind, pipeline_id: pipelineId, quick: cleanQuick(quick), today_and_past: todayOnly, q: q || null, filter };
  const board = useQuery({ queryKey: ["board", body, refreshKey], queryFn: () => api("/items/board", { method: "POST", json: body }) });
  const [cols, setCols] = useState<Column[]>([]);
  const [over, setOver] = useState<string | null>(null);
  const drag = useRef<{ card: Card; from: string } | null>(null);
  useEffect(() => { if (board.data) setCols(board.data.columns); }, [board.data]);

  async function more(i: number) {
    const c = cols[i];
    if (c.items.length >= c.count) return;
    const r = await api("/items/column", { method: "POST", json: { ...body, stage_id: c.stage.id, offset: c.items.length } });
    setCols((cs) => cs.map((x, j) => (j === i ? { ...x, items: [...x.items, ...r.items] } : x)));
  }

  async function drop(toStage: string) {
    setOver(null);
    const d = drag.current;
    drag.current = null;
    if (!d || d.from === toStage) return;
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
    <div className="flex h-[calc(100vh-13rem)] gap-3 overflow-x-auto pb-2" role="list" aria-label="کاریز">
      {cols.map((c, i) => (
        <section key={c.stage.id} role="listitem" aria-label={c.stage.name} data-testid="stage-column" data-stage={c.stage.name}
          onDragOver={(e) => { e.preventDefault(); setOver(c.stage.id); }} onDragLeave={() => setOver(null)} onDrop={() => drop(c.stage.id)}
          className={`flex h-full w-72 shrink-0 flex-col overflow-hidden rounded-2xl border bg-ov4 transition-colors duration-150 ${over === c.stage.id ? "border-accent border-dashed bg-brand-soft" : "border-line"}`}>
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
              <ItemCard key={card.id ?? card.title} c={card} draggable={!card.masked}
                onDragStart={(e) => { drag.current = { card, from: c.stage.id }; e.dataTransfer.effectAllowed = "move"; e.dataTransfer.setData("text/plain", card.id); }} />
            ))}
            {c.items.length < c.count && <button className="text-xs text-brand" onClick={() => more(i)}>نمایش بیشتر (<Num>{c.items.length}</Num> از <Num>{c.count}</Num>)</button>}
            {c.items.length === 0 && (
              <div className="flex flex-1 items-center justify-center rounded-lg border border-dashed border-line p-4 text-center text-xs text-hint">
                موردی نیست — بکشید و رها کنید
              </div>
            )}
          </div>
        </section>
      ))}
    </div>
  );
}
