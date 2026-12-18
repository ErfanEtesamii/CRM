"use client";
// Small pieces shared by the customer-acquisition screens: QR image, copyable link row, weekly-hours editor.
import { useEffect, useState } from "react";
import QRCode from "qrcode";
import { Check, Copy, Download, ExternalLink, Plus, X } from "lucide-react";
import { cn, useToast } from "@/components/ui";

export function useQr(text?: string | null, size = 220) {
  const [src, setSrc] = useState<string | null>(null);
  useEffect(() => {
    if (!text) return setSrc(null);
    QRCode.toDataURL(text, { margin: 1, width: size, errorCorrectionLevel: "M" }).then(setSrc).catch(() => setSrc(null));
  }, [text, size]);
  return src;
}

export function QrBox({ text, name, size = 132 }: { text: string; name: string; size?: number }) {
  const src = useQr(text, 480);
  if (!src) return <div style={{ width: size, height: size }} className="skeleton rounded-xl" aria-hidden />;
  return (
    <a href={src} download={`${name}.png`} title="دانلود QR برای چاپ" className="group relative block shrink-0 self-start rounded-xl border border-line bg-[var(--knob)] p-1.5">
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src={src} alt={`QR ${name}`} width={size} height={size} className="rounded-lg" />
      <span className="absolute inset-0 hidden items-center justify-center rounded-xl bg-card/80 text-xs font-bold text-brand group-hover:flex"><Download size={16} aria-hidden /> دانلود</span>
    </a>
  );
}

export function LinkRow({ url, className }: { url: string; className?: string }) {
  const toast = useToast();
  const [ok, setOk] = useState(false);
  const copy = async () => {
    try { await navigator.clipboard.writeText(url); setOk(true); toast.success("لینک کپی شد"); setTimeout(() => setOk(false), 1500); } catch { toast.error("کپی انجام نشد"); }
  };
  return (
    <div className={cn("flex min-w-0 items-center gap-1 rounded-lg bg-field px-2 py-1", className)}>
      <span dir="ltr" className="min-w-0 flex-1 truncate text-xs text-hint">{url.replace(/^https?:\/\//, "")}</span>
      <button type="button" onClick={copy} aria-label="کپی لینک" className="flex h-7 w-7 items-center justify-center rounded-md text-hint hover:bg-ov hover:text-text">{ok ? <Check size={14} /> : <Copy size={14} />}</button>
      <a href={url} target="_blank" rel="noreferrer" aria-label="باز کردن" className="flex h-7 w-7 items-center justify-center rounded-md text-hint hover:bg-ov hover:text-text"><ExternalLink size={14} /></a>
    </div>
  );
}

// python weekday keys (Mon=0) shown in Persian week order (Saturday first)
export const WEEK_ORDER: [string, string][] = [["5", "شنبه"], ["6", "یکشنبه"], ["0", "دوشنبه"], ["1", "سه‌شنبه"], ["2", "چهارشنبه"], ["3", "پنجشنبه"], ["4", "جمعه"]];

export function WeeklyHours({ value, onChange }: { value: Record<string, string[][]>; onChange: (v: Record<string, string[][]>) => void }) {
  const set = (k: string, wins: string[][]) => onChange({ ...value, [k]: wins });
  return (
    <div className="divide-y divide-line rounded-xl border border-line">
      {WEEK_ORDER.map(([k, label]) => {
        const wins = value[k] ?? [];
        return (
          <div key={k} className="flex flex-wrap items-center gap-2 px-3 py-2">
            <span className={cn("w-20 text-sm font-bold", !wins.length && "text-hint")}>{label}</span>
            {wins.length === 0 && <span className="text-xs text-hint">تعطیل</span>}
            {wins.map((w, i) => (
              <span key={i} className="inline-flex items-center gap-1 rounded-lg bg-field px-1.5 py-1">
                <input type="time" aria-label={`${label} شروع`} value={w[0]} onChange={(e) => set(k, wins.map((x, j) => (j === i ? [e.target.value, x[1]] : x)))} className="bg-transparent text-xs outline-none" dir="ltr" />
                <span className="text-hint">تا</span>
                <input type="time" aria-label={`${label} پایان`} value={w[1]} onChange={(e) => set(k, wins.map((x, j) => (j === i ? [x[0], e.target.value] : x)))} className="bg-transparent text-xs outline-none" dir="ltr" />
                <button type="button" aria-label="حذف بازه" onClick={() => set(k, wins.filter((_, j) => j !== i))} className="text-hint hover:text-danger"><X size={13} /></button>
              </span>
            ))}
            <button type="button" onClick={() => set(k, [...wins, wins.length ? ["14:00", "17:00"] : ["09:00", "13:00"]])} className="mr-auto inline-flex h-7 items-center gap-1 rounded-md px-2 text-xs text-brand hover:bg-brand-soft"><Plus size={13} /> بازه</button>
          </div>
        );
      })}
    </div>
  );
}

export const RATING: Record<string, { label: string; tone: "danger" | "warning" | "info" }> = {
  hot: { label: "داغ", tone: "danger" }, warm: { label: "گرم", tone: "warning" }, cold: { label: "سرد", tone: "info" },
};
