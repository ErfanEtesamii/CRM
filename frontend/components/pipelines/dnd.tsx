"use client";
// Shared drag-and-drop for the kanban and forecast boards (dnd-kit): mouse after 6px, touch after a 200ms hold
// (so a swipe still scrolls the board), keyboard (space to lift, arrows to move, space to drop), Persian
// screen-reader announcements, and auto-scroll near the board edges (built into DndContext).
import { useRef } from "react";
import {
  KeyboardSensor, MouseSensor, TouchSensor, useDraggable, useDroppable, useSensor, useSensors,
  type Announcements, type ScreenReaderInstructions,
} from "@dnd-kit/core";
import { cn } from "@/components/ui";

export function useBoardSensors() {
  return useSensors(
    useSensor(MouseSensor, { activationConstraint: { distance: 6 } }),
    useSensor(TouchSensor, { activationConstraint: { delay: 200, tolerance: 6 } }),
    useSensor(KeyboardSensor),
  );
}

const nameOf = (x: any) => x?.data?.current?.label ?? "کارت";
const zoneOf = (x: any) => x?.data?.current?.label ?? "";

export const faAnnouncements: Announcements = {
  onDragStart: ({ active }) => `${nameOf(active)} برداشته شد.`,
  onDragOver: ({ active, over }) => (over ? `${nameOf(active)} روی ${zoneOf(over)} است.` : `${nameOf(active)} بیرون از ستون‌ها است.`),
  onDragEnd: ({ active, over }) => (over ? `${nameOf(active)} در ${zoneOf(over)} رها شد.` : `${nameOf(active)} سر جایش برگشت.`),
  onDragCancel: ({ active }) => `جابه‌جایی ${nameOf(active)} لغو شد.`,
};

export const faInstructions: ScreenReaderInstructions = {
  draggable: "برای برداشتن کارت فاصله یا اینتر را بزنید، با کلیدهای جهت جابه‌جا کنید، دوباره فاصله برای رها کردن و Escape برای لغو.",
};

/** A card that can be picked up. Swallows the click that follows a drag so the card link does not open. */
export function DraggableCard({ id, data, disabled, children }: { id: string; data: any; disabled?: boolean; children: React.ReactNode }) {
  const { attributes, listeners, setNodeRef, isDragging } = useDraggable({ id, data, disabled });
  const dragged = useRef(0);
  if (isDragging) dragged.current = Date.now();
  return (
    <div ref={setNodeRef} {...attributes} {...listeners} aria-roledescription="کارت قابل جابه‌جایی"
      onClickCapture={(e) => { if (Date.now() - dragged.current < 400) { e.preventDefault(); e.stopPropagation(); } }}
      className={cn("touch-manipulation rounded-xl outline-none focus-visible:ring-2 focus-visible:ring-accent", isDragging && "opacity-40")}>
      {children}
    </div>
  );
}

/** A column (stage or month) that accepts cards. */
export function DropZone({ id, label, className, overClassName, children, ...rest }: {
  id: string; label: string; className?: string; overClassName?: string; children: React.ReactNode;
} & Omit<React.HTMLAttributes<HTMLElement>, "className" | "children">) {
  const { setNodeRef, isOver } = useDroppable({ id, data: { label } });
  return <section ref={setNodeRef} {...rest} className={cn(className, isOver && overClassName)}>{children}</section>;
}
