"use client";
// One global toast stack: useToast().success("ذخیره شد"). Same verb as the button that caused it.
import { AlertCircle, CheckCircle2, Info, X } from "lucide-react";
import { createContext, useCallback, useContext, useRef, useState, type ReactNode } from "react";
import { cn } from "@/components/ui/cn";

type Kind = "success" | "error" | "info";
type T = { id: number; kind: Kind; text: string; action?: { label: string; run: () => void } };
type Api = { success: (t: string, a?: T["action"]) => void; error: (t: string, a?: T["action"]) => void; info: (t: string) => void };
const Ctx = createContext<Api>({ success() {}, error() {}, info() {} });
export const useToast = () => useContext(Ctx);
const GOOD = /(شد|موفق|ذخیره|کپی|ارسال|انجام|ثبت)\s*[.!🎉]*$/;
/** drop-in for the old `setToast(text)` helpers: success wording shows as success, anything else as an error */
export function useFlash() {
  const t = useToast();
  return useCallback((text: string) => { const x = (text ?? "").replace(/\s*🎉/g, "").trim(); if (!x) return; (GOOD.test(x) ? t.success : t.error)(x); }, [t]);
}

const ICON = { success: CheckCircle2, error: AlertCircle, info: Info };
const TONE = { success: "text-success", error: "text-danger", info: "text-info" };

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<T[]>([]);
  const seq = useRef(0);
  const timers = useRef(new Map<number, ReturnType<typeof setTimeout>>());
  const dismiss = useCallback((id: number) => { clearTimeout(timers.current.get(id)); timers.current.delete(id); setItems((l) => l.filter((x) => x.id !== id)); }, []);
  const arm = useCallback((id: number, ms: number) => { timers.current.set(id, setTimeout(() => dismiss(id), ms)); }, [dismiss]);
  const push = useCallback((kind: Kind, text: string, action?: T["action"]) => {
    const id = ++seq.current;
    setItems((l) => [...l.slice(-3), { id, kind, text, action }]);
    arm(id, kind === "error" ? 7000 : 4000);
  }, [arm]);
  const api: Api = {
    success: (t, a) => push("success", t, a), error: (t, a) => push("error", t, a), info: (t) => push("info", t),
  };
  return (
    <Ctx.Provider value={api}>
      {children}
      <div className="pointer-events-none fixed bottom-20 left-4 z-[70] flex w-[min(24rem,calc(100vw-2rem))] flex-col gap-2 lg:bottom-4" aria-live="polite">
        {items.map((t) => {
          const I = ICON[t.kind];
          return (
            <div key={t.id} role={t.kind === "error" ? "alert" : "status"}
              onMouseEnter={() => { clearTimeout(timers.current.get(t.id)); }} onMouseLeave={() => arm(t.id, 2500)}
              className="pointer-events-auto flex animate-pop items-center gap-3 rounded-lg border border-line bg-card2 px-4 py-3 text-sm shadow-md">
              <I size={18} aria-hidden className={cn("shrink-0", TONE[t.kind])} />
              <span className="flex-1">{t.text}</span>
              {t.action && <button className="font-bold text-accent hover:underline" onClick={() => { t.action!.run(); dismiss(t.id); }}>{t.action.label}</button>}
              <button aria-label="بستن" className="text-hint hover:text-text" onClick={() => dismiss(t.id)}><X size={14} /></button>
            </div>
          );
        })}
      </div>
    </Ctx.Provider>
  );
}
