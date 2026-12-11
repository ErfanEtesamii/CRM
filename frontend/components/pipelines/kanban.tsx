"use client";
// Kanban (SPEC 4.2.2): arrow-shaped stage headers with count and sum, 20 cards per column with lazy load,
// HTML5 drag and drop with optimistic move; on error the card snaps back and a toast explains why.
import { useEffect, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api, ApiError } from "@/lib/api";
import { faDigits, money } from "@/lib/fa";
import { Empty } from "@/components/ui";
import ItemCard from "@/components/pipelines/item-card";
import QuickAdd from "@/components/pipelines/quick-add";
import { cleanQuick, type Card, type Kind, type Quick } from "@/lib/pipelines";

type Column = { stage: any; count: number; sum: number | null; items: Card[] };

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

  if (board.isLoading) return <p className="text-sm text-stone-500">در حال بارگذاری…</p>;
  if (board.error) return <Empty title="خطا" hint={(board.error as Error).message} />;
  return (
    <div className="flex gap-3 overflow-x-auto pb-4" role="list" aria-label="کاریز">
      {cols.map((c, i) => (
        <section key={c.stage.id} role="listitem" aria-label={c.stage.name} data-testid="stage-column" data-stage={c.stage.name}
          onDragOver={(e) => { e.preventDefault(); setOver(c.stage.id); }} onDragLeave={() => setOver(null)} onDrop={() => drop(c.stage.id)}
          className={`flex w-64 shrink-0 flex-col rounded-xl bg-stone-100 dark:bg-stone-800/60 ${over === c.stage.id ? "ring-2 ring-brand" : ""}`}>
          <header className="relative mb-2 bg-brand px-3 py-2 text-white [clip-path:polygon(0_0,92%_0,100%_50%,92%_100%,0_100%,8%_50%)] first:rounded-t-xl" title={c.stage.description || undefined}>
            <p className="truncate text-sm font-medium">{c.stage.emoji} {c.stage.name}</p>
            <p className="text-xs opacity-90">{faDigits(c.count)} مورد{c.sum !== null && kind === "deal" ? ` · ${money(c.sum)}` : ""}</p>
          </header>
          <div className="flex max-h-[70vh] flex-col gap-2 overflow-y-auto px-2 pb-2"
            onScroll={(e) => { const t = e.currentTarget; if (t.scrollTop + t.clientHeight > t.scrollHeight - 40) more(i); }}>
            {i === 0 && <QuickAdd kind={kind} pipelineId={pipelineId} onDone={() => board.refetch()} />}
            {c.items.map((card) => (
              <ItemCard key={card.id ?? card.title} c={card} draggable={!card.masked}
                onDragStart={(e) => { drag.current = { card, from: c.stage.id }; e.dataTransfer.effectAllowed = "move"; e.dataTransfer.setData("text/plain", card.id); }} />
            ))}
            {c.items.length < c.count && <button className="text-xs text-brand" onClick={() => more(i)}>نمایش بیشتر ({faDigits(c.items.length)} از {faDigits(c.count)})</button>}
          </div>
        </section>
      ))}
    </div>
  );
}
