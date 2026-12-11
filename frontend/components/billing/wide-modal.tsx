"use client";
import type { ReactNode } from "react";
import { X } from "lucide-react";
import { cn } from "@/components/ui";

export default function WideModal({ title, onClose, children, size = "xl" }: { title: string; onClose: () => void; children: ReactNode; size?: "lg" | "xl" }) {
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4" onClick={onClose} onKeyDown={(e) => e.key === "Escape" && onClose()}>
      <div role="dialog" aria-label={title} className={cn("max-h-[92vh] w-full overflow-y-auto rounded-xl bg-white p-5 shadow-xl dark:bg-stone-900", size === "xl" ? "max-w-6xl" : "max-w-3xl")} onClick={(e) => e.stopPropagation()}>
        <div className="mb-4 flex items-center justify-between">
          <h2 className="text-lg font-bold">{title}</h2>
          <button aria-label="بستن" onClick={onClose}><X size={18} /></button>
        </div>
        {children}
      </div>
    </div>
  );
}
