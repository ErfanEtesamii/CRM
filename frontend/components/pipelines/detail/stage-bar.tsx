"use client";
// The clickable stage bar at the top of the deal/case detail page.
import { cn } from "@/components/ui";

export default function StageBar({ stages, curIdx, currentStageId, isOpen, canEdit, onMove }: {
  stages: any[]; curIdx: number; currentStageId: string; isOpen: boolean; canEdit: boolean; onMove: (stageId: string) => void;
}) {
  return (
    <nav aria-label="مراحل" className="flex overflow-x-auto">
      {stages.map((s: any, i: number) => (
        <button key={s.id} disabled={!isOpen || !canEdit} title={s.description || s.name} aria-current={s.id === currentStageId ? "step" : undefined}
          onClick={() => s.id !== currentStageId && onMove(s.id)}
          className={cn("min-w-28 flex-1 px-4 py-2 text-xs [clip-path:polygon(0_0,90%_0,100%_50%,90%_100%,0_100%,10%_50%)]",
            i < curIdx ? "bg-accent/70 text-on-accent" : i === curIdx ? "bg-accent font-bold text-on-accent" : "bg-card2 text-hint hover:bg-ov ")}>
          {s.emoji} {s.name}
        </button>
      ))}
    </nav>
  );
}
